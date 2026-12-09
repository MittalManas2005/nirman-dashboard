import { useState } from "react";
import { Link } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Sankey, Tooltip, XAxis, YAxis,
} from "recharts";
import { api } from "../lib/api";
import { Card, ErrorBox, PROGRAM_COLORS, Spinner, Stat, fmtDateTime } from "../components/ui";

const STATUS_COLORS: Record<string, string> = { active: "#0ea5e9", completed: "#10b981", dropped_out: "#f43f5e", on_hold: "#f59e0b" };
const NAMES: Record<string, string> = { SA: "School Adoption", SD: "Skill Development", IH: "Impact Hiring" };

export default function Dashboard() {
  const [program, setProgram] = useState("");
  const [district, setDistrict] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const q = useQuery({
    queryKey: ["dashboard", program, district, from, to],
    queryFn: () => api<any>("/api/dashboard", { query: { program, district, date_from: from, date_to: to } }),
    placeholderData: keepPreviousData,
    refetchInterval: 15000,
  });
  if (q.isLoading) return <Spinner />;
  if (q.error) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data;
  const k = d.kpis;

  return (
    <div className={`space-y-4 ${q.isFetching ? "opacity-90" : ""}`}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="h1">Dashboard</h1>
        <div className="flex flex-wrap gap-2 items-end">
          <select className="input w-44" value={program} onChange={(e) => setProgram(e.target.value)} aria-label="Program filter">
            <option value="">All programs</option>
            {d.programs.map((p: any) => <option key={p.code} value={p.code}>{p.name}</option>)}
          </select>
          <select className="input w-44" value={district} onChange={(e) => setDistrict(e.target.value)} aria-label="District filter">
            <option value="">All districts</option>
            {d.districts.map((x: string) => <option key={x}>{x}</option>)}
          </select>
          <label className="text-xs text-slate-500">Enrolled from<input type="date" className="input" value={from} onChange={(e) => setFrom(e.target.value)} /></label>
          <label className="text-xs text-slate-500">to<input type="date" className="input" value={to} onChange={(e) => setTo(e.target.value)} /></label>
          {(program || district || from || to) && <button className="btn-secondary" onClick={() => { setProgram(""); setDistrict(""); setFrom(""); setTo(""); }}>Clear</button>}
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Stat label="Unique beneficiaries" value={k.beneficiaries.toLocaleString()} hint="after linking across portals" />
        <Stat label="Source records" value={k.source_records.toLocaleString()}
          hint={Object.entries(k.records_per_portal).map(([p, n]: any) => `${p} ${n.toLocaleString()}`).join(" · ")} />
        <Stat label="In 2+ programs" value={k.multi_program.toLocaleString()} hint="linked across programs" />
        <Stat label="Active enrollments" value={k.active_enrollments.toLocaleString()} />
        <Link to="/suggestions"><Stat label="Open next-stage suggestions" value={k.open_suggestions.toLocaleString()} hint="review and contact →" /></Link>
        <Link to="/review"><Stat label="Review queue" value={k.review_queue.toLocaleString()} hint="possible duplicates →" /></Link>
        <Link to="/campaigns"><Stat label="Messages this month" value={k.messages_this_month.toLocaleString()} hint="sent or dry run" /></Link>
        <Stat label="Invalid phones" value={d.quality.invalid_phone_total.toLocaleString()} hint="across all portals" />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card title="Journey across programs" className="xl:col-span-2"><Journey funnel={d.funnel} /></Card>
        <Card title="Recent activity">
          <ul className="space-y-2 text-sm max-h-80 overflow-y-auto">
            {d.activity.length === 0 && <li className="text-slate-400">No activity yet.</li>}
            {d.activity.map((a: any) => (
              <li key={a.id} className="border-b border-slate-100 pb-1 last:border-0">
                <div>{a.summary}</div>
                <div className="text-xs text-slate-400">{fmtDateTime(a.ts)} · {a.user}</div>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title="Enrollments started per month">
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={d.trend} margin={{ left: -10, right: 10 }}>
              <CartesianGrid stroke="#f1f5f9" />
              <XAxis dataKey="month" tick={{ fontSize: 11 }} minTickGap={24} />
              <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
              <Tooltip />
              <Legend />
              {["SA", "SD", "IH"].map((c) => <Line key={c} type="monotone" dataKey={c} name={NAMES[c]} stroke={PROGRAM_COLORS[c]} dot={false} strokeWidth={2} />)}
            </LineChart>
          </ResponsiveContainer>
        </Card>
        <Card title="Enrollment status by program">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={Object.entries(d.status).map(([c, s]: any) => ({ program: NAMES[c] || c, ...s }))} margin={{ left: -10 }}>
              <CartesianGrid stroke="#f1f5f9" />
              <XAxis dataKey="program" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
              <Tooltip />
              <Legend />
              {Object.keys(STATUS_COLORS).map((s) => <Bar key={s} dataKey={s} name={s.replace("_", " ")} stackId="a" fill={STATUS_COLORS[s]} />)}
            </BarChart>
          </ResponsiveContainer>
        </Card>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title="Data quality">
          <table className="w-full text-sm">
            <thead><tr>{["Portal", "Records", "No phone", "No DOB", "Exact DOB", "No guardian", "Invalid phone"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody>
              {Object.entries(d.quality.per_portal).map(([p, v]: any) => (
                <tr key={p}>
                  <td className="td font-medium">{p}</td><td className="td">{v.records.toLocaleString()}</td>
                  <td className="td">{v.missing_phone_pct}%</td><td className="td">{v.missing_dob_pct}%</td><td className="td">{v.exact_dob_pct}%</td>
                  <td className="td">{v.missing_guardian_pct}%</td><td className="td">{v.invalid_phone}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="grid grid-cols-2 gap-4 mt-4 text-sm">
            <div>
              <div className="text-xs font-medium uppercase text-slate-500 mb-1">How records were linked</div>
              <MixBar data={d.quality.match_status} labels={{ auto_linked: "auto-linked", linked_manual: "reviewed / manual", new_master: "new person", pending_review: "awaiting review" }} />
            </div>
            <div>
              <div className="text-xs font-medium uppercase text-slate-500 mb-1">OCR</div>
              <div>Approval rate: <b>{d.quality.ocr.approval_rate ?? "-"}{d.quality.ocr.approval_rate != null && "%"}</b></div>
              <div className="text-xs text-slate-500">{d.quality.ocr.verified ?? 0} verified · {d.quality.ocr.rejected ?? 0} rejected · {d.quality.ocr.pending_review ?? 0} waiting</div>
            </div>
          </div>
        </Card>
        <Card title="Beneficiaries by district">
          <ResponsiveContainer width="100%" height={Math.max(220, d.geography.slice(0, 15).length * 24)}>
            <BarChart data={d.geography.slice(0, 15)} layout="vertical" margin={{ left: 40, right: 10 }}>
              <CartesianGrid stroke="#f1f5f9" />
              <XAxis type="number" tick={{ fontSize: 11 }} allowDecimals={false} />
              <YAxis type="category" dataKey="district" tick={{ fontSize: 11 }} width={110} />
              <Tooltip />
              <Legend />
              {["SA", "SD", "IH"].map((c) => <Bar key={c} dataKey={c} name={NAMES[c]} stackId="g" fill={PROGRAM_COLORS[c]} />)}
            </BarChart>
          </ResponsiveContainer>
          {d.geography.length > 15 && <div className="text-xs text-slate-400">Top 15 of {d.geography.length} districts. Bars count program memberships.</div>}
        </Card>
      </div>
    </div>
  );
}

function MixBar({ data, labels }: { data: Record<string, number>; labels: Record<string, string> }) {
  const total = Object.values(data).reduce((a, b) => a + b, 0) || 1;
  const colors: Record<string, string> = { auto_linked: "#10b981", linked_manual: "#8b5cf6", new_master: "#6366f1", pending_review: "#f59e0b" };
  return (
    <div>
      <div className="flex h-3 rounded overflow-hidden">
        {Object.entries(data).map(([k, v]) => <div key={k} style={{ width: `${(100 * v) / total}%`, background: colors[k] || "#94a3b8" }} title={`${labels[k] || k}: ${v}`} />)}
      </div>
      <ul className="text-xs mt-1 space-y-0.5">
        {Object.entries(data).map(([k, v]) => (
          <li key={k} className="flex items-center gap-1"><span className="w-2 h-2 rounded-full inline-block" style={{ background: colors[k] || "#94a3b8" }} />{labels[k] || k}: {v.toLocaleString()} ({Math.round((100 * v) / total)}%)</li>
        ))}
      </ul>
    </div>
  );
}

function Journey({ funnel }: { funnel: any }) {
  const f = funnel.flows;
  const nodes = [
    { name: "School Adoption" }, { name: "Skill Development" }, { name: "Impact Hiring" },
    { name: "Dropped out (school)" }, { name: "Still in school" }, { name: "Completed, eligible / not yet in SD" },
    { name: "Dropped out (skilling)" }, { name: "Skilled, not yet hired" },
  ];
  const links = [
    { source: 0, target: 1, value: f["SA->SD"] }, { source: 0, target: 2, value: f["SA->IH (direct)"] },
    { source: 0, target: 3, value: f["SA dropped out"] }, { source: 0, target: 4, value: f["SA still active"] },
    { source: 0, target: 5, value: f["SA completed, not yet in SD"] },
    { source: 1, target: 2, value: f["SD->IH"] }, { source: 1, target: 6, value: f["SD dropped out"] },
    { source: 1, target: 7, value: f["SD active / completed, not yet in IH"] },
  ].filter((l) => l.value > 0);
  const used = new Set(links.flatMap((l) => [l.source, l.target]));
  const keep = nodes.map((_, i) => i).filter((i) => used.has(i));
  const idx = new Map(keep.map((i, j) => [i, j]));
  const data = { nodes: keep.map((i) => nodes[i]), links: links.map((l) => ({ ...l, source: idx.get(l.source)!, target: idx.get(l.target)! })) };
  const nodeColor = (name: string) => name === "School Adoption" ? PROGRAM_COLORS.SA : name === "Skill Development" ? PROGRAM_COLORS.SD : name === "Impact Hiring" ? PROGRAM_COLORS.IH : name.startsWith("Dropped") ? "#f43f5e" : "#94a3b8";
  return (
    <div>
      <div className="flex flex-wrap gap-4 text-sm mb-2">
        {funnel.stages.map((s: any) => <span key={s.code}><span className="inline-block w-2 h-2 rounded-full mr-1" style={{ background: PROGRAM_COLORS[s.code] }} />{s.name}: <b>{s.people.toLocaleString()}</b> people</span>)}
      </div>
      {data.links.length === 0 ? <div className="text-sm text-slate-400 py-8 text-center">No flows for this filter.</div> : (
        <ResponsiveContainer width="100%" height={300}>
          <Sankey data={data} nodePadding={24} margin={{ left: 10, right: 190, top: 10, bottom: 10 }} link={{ stroke: "#cbd5e1" }}
            node={({ x, y, width, height, payload }: any) => (
              <g>
                <rect x={x} y={y} width={width} height={height} fill={nodeColor(payload.name)} rx={2} />
                <text x={x + width + 6} y={y + height / 2} dy={4} fontSize={12} fill="#334155">{payload.name} ({payload.value.toLocaleString()})</text>
              </g>
            )}>
            <Tooltip />
          </Sankey>
        </ResponsiveContainer>
      )}
      <div className="text-sm text-slate-600 mt-2">
        Eligible but not enrolled (open or contacted suggestions):{" "}
        {Object.entries(funnel.eligible_not_enrolled).map(([c, n]: any) => <Link key={c} to="/suggestions" className="mr-3 text-indigo-700 hover:underline">{NAMES[c] || c}: <b>{n}</b></Link>)}
        {Object.keys(funnel.eligible_not_enrolled).length === 0 && "none"}
      </div>
    </div>
  );
}
