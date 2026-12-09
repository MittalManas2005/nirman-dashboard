import { useState } from "react";
import { Link } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Badge, Card, Empty, ErrorBox, Pagination, Spinner, fmtDateTime } from "../components/ui";

const SENSITIVE = new Set(["view_profile", "reveal_contact", "export", "merge", "unmerge", "unlink", "send", "import", "view_scan"]);

export default function AuditLog() {
  const [action, setAction] = useState("");
  const [entity, setEntity] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(1);
  const q = useQuery({
    queryKey: ["audit", action, entity, from, to, page],
    queryFn: () => api<any>("/api/audit-log", { query: { action, entity_type: entity, date_from: from, date_to: to, page, page_size: 50 } }),
    placeholderData: keepPreviousData,
  });
  const link = (a: any) => a.entity_type === "beneficiary" && a.entity_id ? <Link className="text-indigo-600 hover:underline" to={`/beneficiaries/${a.entity_id}`}>#{a.entity_id}</Link>
    : a.entity_type === "ocr_document" && a.entity_id ? <Link className="text-indigo-600 hover:underline" to={`/ocr/${a.entity_id}`}>#{a.entity_id}</Link>
    : a.entity_type === "campaign" && a.entity_id ? <Link className="text-indigo-600 hover:underline" to={`/campaigns?id=${a.entity_id}`}>#{a.entity_id}</Link>
    : a.entity_id ? `#${a.entity_id}` : "";
  return (
    <div className="space-y-4">
      <h1 className="h1">Audit log</h1>
      <Card>
        <div className="flex flex-wrap gap-2 mb-3 items-end">
          <select className="input w-48" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} aria-label="Action">
            <option value="">All actions</option>{q.data?.actions.map((a: string) => <option key={a}>{a}</option>)}
          </select>
          <select className="input w-48" value={entity} onChange={(e) => { setEntity(e.target.value); setPage(1); }} aria-label="Entity">
            <option value="">All entities</option>{q.data?.entity_types.map((a: string) => <option key={a}>{a}</option>)}
          </select>
          <label className="text-xs text-slate-500">From<input type="date" className="input" value={from} onChange={(e) => { setFrom(e.target.value); setPage(1); }} /></label>
          <label className="text-xs text-slate-500">To<input type="date" className="input" value={to} onChange={(e) => { setTo(e.target.value); setPage(1); }} /></label>
        </div>
        <ErrorBox error={q.error} />
        {q.isLoading ? <Spinner /> : q.data.items.length === 0 ? <Empty>No entries.</Empty> : (
          <table className="w-full text-sm">
            <thead><tr>{["When", "User", "Action", "Entity", "Detail"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody className={q.isFetching ? "opacity-60" : ""}>
              {q.data.items.map((a: any) => (
                <tr key={a.id} className="align-top">
                  <td className="td text-xs whitespace-nowrap">{fmtDateTime(a.ts)}</td>
                  <td className="td text-xs">{a.user}</td>
                  <td className="td"><Badge tone={SENSITIVE.has(a.action) ? "amber" : "gray"}>{a.action}</Badge></td>
                  <td className="td text-xs">{a.entity_type} {link(a)}</td>
                  <td className="td text-xs font-mono text-slate-500 max-w-md truncate" title={a.detail ? JSON.stringify(a.detail) : ""}>{a.detail ? JSON.stringify(a.detail) : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {q.data && <Pagination page={page} pageSize={50} total={q.data.total} onPage={setPage} />}
      </Card>
    </div>
  );
}
