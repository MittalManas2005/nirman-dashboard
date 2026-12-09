"""Dashboard aggregates (plan section 11.1). Filters: program, district, date range (enrollment start)."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (AppUser, AuditLog, Beneficiary, Enrollment, MatchCandidate, NextStageSuggestion, Notification,
                      OcrDocument, Portal, Program, SourceRecord)
from ..security import admin_required
from .common import iso

router = APIRouter(tags=["dashboard"])
ACTIVITY_ACTIONS = ["import", "merge", "unmerge", "unlink", "send", "ocr_verify", "ocr_reject", "review_same", "review_different",
                    "update_rule", "refresh_suggestions"]


def _in_range(d: date | None, start: date | None, end: date | None) -> bool:
    if start is None and end is None:
        return True
    if d is None:
        return False
    return (start is None or d >= start) and (end is None or d <= end)


@router.get("/api/dashboard")
def dashboard(program: str | None = None, district: str | None = None, date_from: date | None = None,
              date_to: date | None = None, db: Session = Depends(get_db), _: AppUser = Depends(admin_required)):
    progs = {p.id: p for p in db.scalars(select(Program).order_by(Program.stage_order))}
    code_of = {pid: p.code for pid, p in progs.items()}
    portals = {p.id: p for p in db.scalars(select(Portal).order_by(Portal.id))}

    # ---- population in scope
    bens = {b.id: b for b in db.scalars(select(Beneficiary).where(Beneficiary.status == "active"))}
    enr_by: dict[int, list[Enrollment]] = defaultdict(list)
    for e in db.scalars(select(Enrollment)):
        if e.beneficiary_id in bens:
            enr_by[e.beneficiary_id].append(e)

    def in_scope(bid: int) -> bool:
        b = bens[bid]
        if district and b.district != district:
            return False
        es = enr_by.get(bid, [])
        if program and not any(code_of[e.program_id] == program for e in es):
            return False
        if (date_from or date_to) and not any(_in_range(e.start_date, date_from, date_to) for e in es):
            return False
        return True

    scope = {bid for bid in bens if in_scope(bid)}
    enrollments = [e for bid in scope for e in enr_by.get(bid, [])
                   if (not program or code_of[e.program_id] == program) and _in_range(e.start_date, date_from, date_to)]
    codes_by = {bid: {code_of[e.program_id] for e in enr_by.get(bid, [])} for bid in scope}

    # ---- source records
    recs = db.execute(select(SourceRecord.id, SourceRecord.portal_id, SourceRecord.master_id, SourceRecord.match_status,
                             SourceRecord.normalized_json, SourceRecord.confidence_note, SourceRecord.source_mode)).all()
    recs = [r for r in recs if r.master_id in scope]
    per_portal = Counter(portals[r.portal_id].code for r in recs)

    # ---- KPIs
    open_sugg = db.scalar(select(func.count()).select_from(NextStageSuggestion).where(NextStageSuggestion.status == "open")
                          .where(NextStageSuggestion.beneficiary_id.in_(scope) if (program or district or date_from or date_to) else True))
    review = db.scalar(select(func.count()).select_from(MatchCandidate).where(MatchCandidate.status == "pending"))
    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    sent_month = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.status.in_(["sent", "dry_run"]), Notification.sent_at >= month_start))
    kpis = {
        "beneficiaries": len(scope),
        "source_records": len(recs),
        "records_per_portal": {p.code: per_portal.get(p.code, 0) for p in portals.values()},
        "multi_program": sum(1 for c in codes_by.values() if len(c) >= 2),
        "active_enrollments": sum(1 for e in enrollments if e.status == "active"),
        "open_suggestions": open_sugg,
        "review_queue": review,
        "messages_this_month": sent_month,
    }

    # ---- journey flow (people, not enrollments)
    def has(bid, code, statuses=None):
        return any(code_of[e.program_id] == code and (statuses is None or e.status in statuses) for e in enr_by.get(bid, []))

    sa = [b for b in scope if "SA" in codes_by[b]]
    sd = [b for b in scope if "SD" in codes_by[b]]
    open_by_target = Counter(code_of[s.to_program_id] for s in db.scalars(
        select(NextStageSuggestion).where(NextStageSuggestion.status.in_(["open", "contacted"]))) if s.beneficiary_id in scope)
    flows = {
        "SA->SD": sum(1 for b in sa if "SD" in codes_by[b]),
        "SA->IH (direct)": sum(1 for b in sa if "IH" in codes_by[b] and "SD" not in codes_by[b]),
        "SA dropped out": sum(1 for b in sa if has(b, "SA", {"dropped_out"}) and len(codes_by[b]) == 1),
        "SA still active": sum(1 for b in sa if has(b, "SA", {"active"}) and len(codes_by[b]) == 1),
        "SA completed, not yet in SD": sum(1 for b in sa if has(b, "SA", {"completed"}) and len(codes_by[b]) == 1),
        "SD->IH": sum(1 for b in sd if "IH" in codes_by[b]),
        "SD dropped out": sum(1 for b in sd if has(b, "SD", {"dropped_out"}) and "IH" not in codes_by[b]),
        "SD active / completed, not yet in IH": sum(1 for b in sd if not has(b, "SD", {"dropped_out"}) and "IH" not in codes_by[b]),
    }
    funnel = {
        "stages": [{"code": p.code, "name": p.name, "people": sum(1 for c in codes_by.values() if p.code in c)}
                   for p in progs.values()],
        "flows": flows,
        "eligible_not_enrolled": dict(open_by_target),
    }

    # ---- trend + status
    trend: dict[str, Counter] = defaultdict(Counter)
    status = {p.code: Counter() for p in progs.values()}
    for e in enrollments:
        c = code_of[e.program_id]
        status[c][e.status] += 1
        if e.start_date:
            trend[e.start_date.strftime("%Y-%m")][c] += 1
    months = sorted(trend)
    trend_rows = [{"month": m, **{p.code: trend[m].get(p.code, 0) for p in progs.values()}} for m in months]

    # ---- data quality per portal
    dq = {}
    for p in portals.values():
        rs = [r for r in recs if r.portal_id == p.id]
        n = len(rs) or 1
        nj = [r.normalized_json or {} for r in rs]
        dq[p.code] = {
            "records": len(rs),
            "missing_phone_pct": round(100 * sum(1 for x in nj if not x.get("phones")) / n, 1),
            "missing_dob_pct": round(100 * sum(1 for x in nj if not x.get("dob")) / n, 1),
            "exact_dob_pct": round(100 * sum(1 for x in nj if x.get("dob_precision") == "exact") / n, 1),
            "missing_guardian_pct": round(100 * sum(1 for x in nj if not x.get("guardian")) / n, 1),
            "invalid_phone": sum(1 for r in rs if "phone_invalid" in (r.confidence_note or "")),
        }
    match_mix = Counter(r.match_status for r in recs)
    ocr = dict(db.execute(select(OcrDocument.status, func.count()).group_by(OcrDocument.status)).all())
    decided = ocr.get("verified", 0) + ocr.get("rejected", 0)
    quality = {
        "per_portal": dq,
        "match_status": dict(match_mix),
        "ocr": {**ocr, "approval_rate": round(100 * ocr.get("verified", 0) / decided, 1) if decided else None},
        "invalid_phone_total": sum(v["invalid_phone"] for v in dq.values()),
    }

    # ---- geography
    geo: dict[str, Counter] = defaultdict(Counter)
    for bid in scope:
        d = bens[bid].district or "Unknown"
        geo[d]["total"] += 1
        for c in codes_by[bid]:
            geo[d][c] += 1
    geography = sorted(({"district": d, **dict(c)} for d, c in geo.items()), key=lambda r: -r["total"])

    # ---- activity
    users = {u.id: u.email for u in db.scalars(select(AppUser))}
    acts = db.scalars(select(AuditLog).where(AuditLog.action.in_(ACTIVITY_ACTIONS)).order_by(AuditLog.id.desc()).limit(15))
    activity = [{"id": a.id, "ts": iso(a.ts), "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id,
                 "user": users.get(a.user_id, "system"), "summary": _summary(a)} for a in acts]

    districts = sorted({b.district for b in bens.values() if b.district})
    return {"kpis": kpis, "funnel": funnel, "trend": trend_rows,
            "status": {k: dict(v) for k, v in status.items()}, "quality": quality, "geography": geography,
            "activity": activity, "districts": districts, "programs": [{"code": p.code, "name": p.name} for p in progs.values()],
            "filters": {"program": program, "district": district, "date_from": iso(date_from), "date_to": iso(date_to)}}


def _summary(a: AuditLog) -> str:
    d = a.detail or {}
    if a.action == "import":
        s = d.get("stats") or {}
        what = d.get("filename") or d.get("mode", "")
        if s:
            return f"Imported {what}: {s.get('new_records', s.get('normalized', 0))} records, {s.get('auto_linked', 0)} linked, {s.get('review', 0)} to review"
        return f"Uploaded {d.get('files', '')} scan(s)" if d.get("mode") == "ocr" else f"Imported {what}"
    if a.action == "send":
        st = d.get("stats") or {}
        return f"Campaign '{d.get('template', '')}' via {d.get('channel', '')}: {st.get('queued', 0)} queued" if st else "Messages re-queued"
    if a.action in ("merge", "unmerge", "unlink"):
        return f"{a.action.title()} beneficiary #{a.entity_id}"
    if a.action in ("review_same", "review_different"):
        return f"Review: candidate #{a.entity_id} marked {'same person' if a.action == 'review_same' else 'different people'}"
    if a.action == "ocr_verify":
        return f"Verified scan #{a.entity_id} ({d.get('records', 0)} records)"
    return a.action.replace("_", " ")
