"""Beneficiaries: typo-tolerant search, profile + timeline, merge/unmerge/unlink, reveal, export."""
from __future__ import annotations

import csv
import io
import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from rapidfuzz import fuzz, process
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import as_of
from ..db import get_db
from ..matching.masters import merge, unlink_record, unmerge
from ..models import (
    AppUser,
    AuditLog,
    Beneficiary,
    Enrollment,
    Event,
    Identifier,
    MatchCandidate,
    MergeLog,
    NextStageSuggestion,
    Notification,
    Portal,
    Program,
    SourceRecord,
)
from ..normalize.contact import mask_email, mask_phone, normalize_phone
from ..normalize.dates import age_on
from ..normalize.names import name_features
from ..security import admin_required
from .common import Page, iso

router = APIRouter(tags=["beneficiaries"])


def _programs_map(db: Session) -> dict[int, Program]:
    return {p.id: p for p in db.scalars(select(Program))}


def _programs_of(db: Session, ids: list[int]) -> dict[int, list[dict]]:
    progs = _programs_map(db)
    out: dict[int, list[dict]] = {i: [] for i in ids}
    if not ids:
        return out
    for e in db.scalars(select(Enrollment).where(Enrollment.beneficiary_id.in_(ids))):
        out.setdefault(e.beneficiary_id, []).append({"program": progs[e.program_id].code, "status": e.status})
    return out


def _age(b: Beneficiary) -> int | None:
    return age_on(b.dob, as_of()) if b.dob else None


def _list_item(b: Beneficiary, programs: list[dict]) -> dict:
    return {
        "id": b.id, "nirmaan_id": b.nirmaan_id, "full_name": b.full_name, "dob": iso(b.dob),
        "dob_precision": b.dob_precision, "age": _age(b), "gender": b.gender, "district": b.district,
        "village": b.village, "phone": mask_phone(b.primary_phone or b.guardian_phone),
        "programs": sorted({p["program"] for p in programs}, key=lambda c: {"SA": 1, "SD": 2, "IH": 3}.get(c, 9)),
        "enrollments": programs, "status": b.status,
    }


@router.get("/api/beneficiaries")
def search(
    q: str | None = None,
    program: str | None = None,
    district: str | None = None,
    enrollment_status: str | None = None,
    multi_program: bool = False,
    page: Page = Depends(),
    db: Session = Depends(get_db),
    _: AppUser = Depends(admin_required),
):
    stmt = select(Beneficiary.id).where(Beneficiary.status == "active")
    if district:
        stmt = stmt.where(Beneficiary.district == district)
    if program or enrollment_status:
        sub = select(Enrollment.beneficiary_id).join(Program, Program.id == Enrollment.program_id)
        if program:
            sub = sub.where(Program.code == program)
        if enrollment_status:
            sub = sub.where(Enrollment.status == enrollment_status)
        stmt = stmt.where(Beneficiary.id.in_(sub))
    if multi_program:
        sub = (select(Enrollment.beneficiary_id).group_by(Enrollment.beneficiary_id)
               .having(func.count(func.distinct(Enrollment.program_id)) > 1))
        stmt = stmt.where(Beneficiary.id.in_(sub))

    ranked: list[int] | None = None
    q = (q or "").strip()
    if q:
        ids_q: list[int] = []
        if re.fullmatch(r"(?i)nop-?\d+", q):
            num = int(re.sub(r"\D", "", q))
            ids_q = list(db.scalars(select(Beneficiary.id).where(Beneficiary.nirmaan_id == f"NOP-{num:06d}")))
            # merged records point to their survivor
            for b in db.scalars(select(Beneficiary).where(Beneficiary.id.in_(ids_q))):
                if b.merged_into_id:
                    ids_q.append(b.merged_into_id)
        elif re.search(r"(?i)^(sch|skl|ih|man)[-\d]", q):
            ids_q = list(db.scalars(select(Identifier.beneficiary_id).where(
                Identifier.type == "portal_id", Identifier.value_normalized.ilike(f"%{q.upper()}%")).limit(200)))
        elif "@" in q:
            ids_q = list(db.scalars(select(Identifier.beneficiary_id).where(
                Identifier.type == "email", Identifier.value_normalized.ilike(f"%{q.lower()}%")).limit(200)))
        elif sum(ch.isdigit() for ch in q) >= 5:
            digits = normalize_phone(q)[0] or re.sub(r"\D", "", q)
            ids_q = list(db.scalars(select(Identifier.beneficiary_id).where(
                Identifier.type == "phone", Identifier.value_normalized.like(f"%{digits}%")).limit(200)))
        else:
            qk = name_features(q)["sorted_key"]
            pool = db.execute(select(Beneficiary.id, Beneficiary.name_key).where(Beneficiary.id.in_(stmt))).all()
            choices = {bid: key for bid, key in pool if key}
            hits = process.extract(qk, choices, scorer=fuzz.WRatio, limit=300, score_cutoff=72)
            ids_q = [bid for _key, _score, bid in hits]
        ranked = list(dict.fromkeys(ids_q))
        stmt = stmt.where(Beneficiary.id.in_(ranked))

    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    if ranked is not None:
        allowed = set(db.scalars(stmt))
        ordered = [i for i in ranked if i in allowed]
        page_ids = ordered[page.offset: page.offset + page.page_size]
    else:
        page_ids = list(db.scalars(stmt.order_by(Beneficiary.id.desc()).offset(page.offset).limit(page.page_size)))
    bens = {b.id: b for b in db.scalars(select(Beneficiary).where(Beneficiary.id.in_(page_ids)))}
    progs = _programs_of(db, page_ids)
    items = [_list_item(bens[i], progs.get(i, [])) for i in page_ids if i in bens]
    districts = sorted(d for d in db.scalars(select(Beneficiary.district).where(Beneficiary.status == "active")
                                             .distinct()) if d)
    return {"items": items, "total": total, "page": page.page, "page_size": page.page_size, "districts": districts}


def _get(db: Session, ben_id: int) -> Beneficiary:
    b = db.get(Beneficiary, ben_id)
    if b is None:
        raise HTTPException(404, "beneficiary not found")
    return b


def _timeline(db: Session, b: Beneficiary, progs: dict[int, Program], consent: bool) -> list[dict]:
    evs = list(db.scalars(select(Event).where(Event.beneficiary_id == b.id)))
    enr_prog = {e.id: progs[e.program_id].code for e in db.scalars(select(Enrollment).where(Enrollment.beneficiary_id == b.id))}
    out = []
    for e in evs:
        prog = enr_prog.get(e.enrollment_id) or (e.meta or {}).get("program")
        desc = e.description
        if not consent and e.derived:
            desc = f"Record exists in {progs_by_code(progs).get(prog, prog)}" if prog else "Record exists"
        out.append({"id": e.id, "type": e.type, "date": iso(e.event_date), "description": desc, "program": prog,
                    "derived": e.derived, "meta": e.meta if consent else {}})
    out.sort(key=lambda x: (x["date"] or "9999", x["id"]))
    return out


def progs_by_code(progs: dict[int, Program]) -> dict[str, str]:
    return {p.code: p.name for p in progs.values()}


@router.get("/api/beneficiaries/{ben_id}")
def profile(ben_id: int, db: Session = Depends(get_db), user: AppUser = Depends(admin_required)):
    b = _get(db, ben_id)
    audit(db, user.id, "view_profile", "beneficiary", b.id, {"nirmaan_id": b.nirmaan_id})
    db.commit()
    progs = _programs_map(db)
    portals = {p.id: p.code for p in db.scalars(select(Portal))}
    consent = b.consent_cross_program
    enrollments = []
    for e in db.scalars(select(Enrollment).where(Enrollment.beneficiary_id == b.id).order_by(Enrollment.start_date)):
        p = progs[e.program_id]
        item = {"id": e.id, "program": p.code, "program_name": p.name, "status": e.status,
                "start_date": iso(e.start_date), "exit_date": iso(e.exit_date), "source_record_id": e.source_record_id}
        if consent:
            item.update({"project_name": e.project_name, "outcome": e.outcome, "program_data": e.program_data})
        enrollments.append(item)
    idents = []
    for i in db.scalars(select(Identifier).where(Identifier.beneficiary_id == b.id).order_by(Identifier.type)):
        if i.type == "aadhaar_hash":
            continue
        v = i.value_normalized
        if i.type == "phone":
            v = mask_phone(v)
        elif i.type == "email":
            v = mask_email(v)
        elif i.type == "aadhaar_last4":
            v = f"xxxx-xxxx-{v}"
        idents.append({"type": i.type, "value": v, "portal": i.portal_code, "is_primary": i.is_primary,
                       "first_seen": iso(i.first_seen), "last_seen": iso(i.last_seen), "source_record_id": i.source_record_id})
    records = []
    for r in db.scalars(select(SourceRecord).where(SourceRecord.master_id == b.id).order_by(SourceRecord.received_at)):
        n = r.normalized_json
        records.append({"id": r.id, "portal": portals.get(r.portal_id), "portal_record_id": r.portal_record_id,
                        "source_mode": r.source_mode, "match_status": r.match_status, "received_at": iso(r.received_at),
                        "name": n["name"]["display"], "dob": n.get("dob"), "dob_precision": n.get("dob_precision"),
                        "district": n.get("district"), "job_id": r.ingestion_job_id})
    suggestions = [{"id": s.id, "to_program": progs[s.to_program_id].code, "to_program_name": progs[s.to_program_id].name,
                    "status": s.status, "reasons": s.reasons if consent else ["Eligibility details hidden (no cross-program consent)"],
                    "created_at": iso(s.created_at)}
                   for s in db.scalars(select(NextStageSuggestion).where(NextStageSuggestion.beneficiary_id == b.id))]
    messages = [{"id": n.id, "channel": n.channel, "language": n.language, "recipient_type": n.recipient_type,
                 "template_code": n.template_code, "status": n.status, "body": n.rendered_body,
                 "scheduled_at": iso(n.scheduled_at), "sent_at": iso(n.sent_at), "error": n.error}
                for n in db.scalars(select(Notification).where(Notification.beneficiary_id == b.id)
                                    .order_by(Notification.id.desc()).limit(50))]
    merges = [{"id": m.id, "from_beneficiary_id": m.from_beneficiary_id,
               "from_nirmaan_id": db.get(Beneficiary, m.from_beneficiary_id).nirmaan_id, "reason": m.reason,
               "created_at": iso(m.created_at), "undone_at": iso(m.undone_at)}
              for m in db.scalars(select(MergeLog).where(MergeLog.into_beneficiary_id == b.id).order_by(MergeLog.id.desc()))]
    pending = list(db.scalars(select(MatchCandidate.id).where(
        MatchCandidate.status == "pending",
        (MatchCandidate.beneficiary_id == b.id) | MatchCandidate.record_a_id.in_([r["id"] for r in records]))))
    trail = [{"id": a.id, "action": a.action, "user_id": a.user_id, "ts": iso(a.ts), "detail": a.detail}
             for a in db.scalars(select(AuditLog).where(AuditLog.entity_type == "beneficiary",
                                                       AuditLog.entity_id == str(b.id)).order_by(AuditLog.id.desc()).limit(30))]
    return {
        "id": b.id, "nirmaan_id": b.nirmaan_id, "full_name": b.full_name, "dob": iso(b.dob),
        "dob_precision": b.dob_precision, "age": _age(b), "gender": b.gender, "guardian_name": b.guardian_name,
        "phone": mask_phone(b.primary_phone), "guardian_phone": mask_phone(b.guardian_phone),
        "email": mask_email(b.primary_email), "district": b.district, "village": b.village,
        "education_level": b.education_level, "consent_cross_program": b.consent_cross_program,
        "consent_contact": b.consent_contact, "preferred_language": b.preferred_language, "status": b.status,
        "merged_into_id": b.merged_into_id, "created_at": iso(b.created_at), "updated_at": iso(b.updated_at),
        "is_minor": (_age(b) or 99) < 18,
        "enrollments": enrollments, "identifiers": idents, "source_records": records,
        "timeline": _timeline(db, b, progs, consent), "suggestions": suggestions, "messages": messages,
        "merges": merges, "pending_review_ids": pending, "audit": trail,
    }


@router.get("/api/beneficiaries/{ben_id}/timeline")
def timeline(ben_id: int, db: Session = Depends(get_db), _: AppUser = Depends(admin_required)):
    b = _get(db, ben_id)
    return _timeline(db, b, _programs_map(db), b.consent_cross_program)


@router.post("/api/beneficiaries/{ben_id}/reveal")
def reveal(ben_id: int, db: Session = Depends(get_db), user: AppUser = Depends(admin_required)):
    """Explicit, audited reveal of full contact details."""
    b = _get(db, ben_id)
    audit(db, user.id, "reveal_contact", "beneficiary", b.id, {"nirmaan_id": b.nirmaan_id})
    db.commit()
    phones = [i.value_normalized for i in b.identifiers if i.type == "phone"]
    return {"phone": b.primary_phone, "guardian_phone": b.guardian_phone, "email": b.primary_email, "all_phones": phones}


class PatchIn(BaseModel):
    consent_cross_program: bool | None = None
    consent_contact: bool | None = None
    preferred_language: str | None = None


@router.patch("/api/beneficiaries/{ben_id}")
def patch(ben_id: int, body: PatchIn, db: Session = Depends(get_db), user: AppUser = Depends(admin_required)):
    b = _get(db, ben_id)
    changes = body.model_dump(exclude_none=True)
    if "preferred_language" in changes and changes["preferred_language"] not in ("en", "hi", "kn"):
        raise HTTPException(422, "language must be en, hi or kn")
    for k, v in changes.items():
        setattr(b, k, v)
    audit(db, user.id, "update", "beneficiary", b.id, changes)
    db.add(Event(beneficiary_id=b.id, type="note", description="Preferences updated: " + ", ".join(
        f"{k}={v}" for k, v in changes.items()), event_date=date.today()))
    db.commit()
    return {"ok": True}


class MergeIn(BaseModel):
    other_id: int
    reason: str = ""


@router.post("/api/beneficiaries/{ben_id}/merge")
def merge_into(ben_id: int, body: MergeIn, db: Session = Depends(get_db), user: AppUser = Depends(admin_required)):
    """Merge `other_id` INTO `ben_id`."""
    try:
        log = merge(db, body.other_id, ben_id, user.id, body.reason or "manual merge")
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    from ..worker import enqueue

    enqueue(db, "refresh_suggestions", {"reason": f"merge {log.id}"})
    db.commit()
    return {"merge_log_id": log.id, "beneficiary_id": ben_id}


@router.post("/api/merges/{log_id}/undo")
def undo_merge(log_id: int, db: Session = Depends(get_db), user: AppUser = Depends(admin_required)):
    try:
        log = unmerge(db, log_id, user.id)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    from ..worker import enqueue

    enqueue(db, "refresh_suggestions", {"reason": f"unmerge {log.id}"})
    db.commit()
    return {"restored_beneficiary_id": log.from_beneficiary_id, "beneficiary_id": log.into_beneficiary_id}


@router.post("/api/source-records/{record_id}/unlink")
def unlink(record_id: int, db: Session = Depends(get_db), user: AppUser = Depends(admin_required)):
    try:
        b = unlink_record(db, record_id, user.id)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    return {"new_beneficiary_id": b.id, "nirmaan_id": b.nirmaan_id}


@router.get("/api/source-records/{record_id}")
def source_record(record_id: int, db: Session = Depends(get_db), user: AppUser = Depends(admin_required)):
    r = db.get(SourceRecord, record_id)
    if r is None:
        raise HTTPException(404)
    n = dict(r.normalized_json)
    n["phones"] = [{**p, "value": mask_phone(p["value"])} for p in n.get("phones") or []]
    if n.get("aadhaar"):
        n["aadhaar"] = {"last4": n["aadhaar"]["last4"]}
    raw = {k: (mask_phone(str(v)) if "phone" in k and v else v) for k, v in (r.raw_json or {}).items()}
    return {"id": r.id, "portal_record_id": r.portal_record_id, "raw": raw, "normalized": n,
            "match_status": r.match_status, "master_id": r.master_id, "warnings": r.confidence_note}


class EnrollIn(BaseModel):
    program_code: str
    start_date: date | None = None
    project_name: str | None = None
    suggestion_id: int | None = None


@router.post("/api/beneficiaries/{ben_id}/enrollments")
def add_enrollment(ben_id: int, body: EnrollIn, db: Session = Depends(get_db), user: AppUser = Depends(admin_required)):
    """Manual enrollment (e.g. after a suggestion is marked enrolled). The portal record links later via matching."""
    b = _get(db, ben_id)
    prog = db.scalars(select(Program).where(Program.code == body.program_code)).one_or_none()
    if prog is None:
        raise HTTPException(404, "unknown program")
    e = Enrollment(beneficiary_id=b.id, program_id=prog.id, status="active", start_date=body.start_date or date.today(),
                   project_name=body.project_name, program_data={"created_manually": True})
    db.add(e)
    db.flush()
    db.add(Event(beneficiary_id=b.id, enrollment_id=e.id, type="enrolled", description=f"Enrolled in {prog.name} (manual)",
                 event_date=e.start_date, meta={"program": prog.code, "suggestion_id": body.suggestion_id}))
    audit(db, user.id, "enroll", "beneficiary", b.id, {"program": prog.code, "suggestion_id": body.suggestion_id})
    db.commit()
    return {"enrollment_id": e.id}


@router.get("/api/beneficiaries-export.csv")
def export(q: str | None = None, program: str | None = None, district: str | None = Query(None),
           db: Session = Depends(get_db), user: AppUser = Depends(admin_required)):
    stmt = select(Beneficiary).where(Beneficiary.status == "active")
    if district:
        stmt = stmt.where(Beneficiary.district == district)
    if program:
        stmt = stmt.where(Beneficiary.id.in_(select(Enrollment.beneficiary_id).join(Program).where(Program.code == program)))
    bens = list(db.scalars(stmt.order_by(Beneficiary.id)))
    progs = _programs_of(db, [b.id for b in bens])
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["nirmaan_id", "full_name", "dob", "gender", "district", "village", "programs", "phone_masked"])
    for b in bens:
        w.writerow([b.nirmaan_id, b.full_name, iso(b.dob), b.gender, b.district, b.village,
                    ";".join(sorted({p["program"] for p in progs.get(b.id, [])})), mask_phone(b.primary_phone or b.guardian_phone)])
    audit(db, user.id, "export", "beneficiary", None, {"rows": len(bens), "program": program, "district": district})
    db.commit()
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=beneficiaries.csv"})
