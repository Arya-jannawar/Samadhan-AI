import { Button } from "./components/ui/button";
import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Clock3, ShieldAlert } from "lucide-react";
import { z } from "zod";
import { queue } from "./contracts";
import { slaView } from "./intelligence";
import { Notice, Pager, Panel, pretty, stamp, useRead } from "./ui";

const views = {
  incidents: ["Incident intelligence", "Open a grievance to compare duplicate candidates and review linked incidents."],
  "work-orders": ["Work orders", "Open a grievance to review simulated work orders and the approvals tied to it."],
  knowledge: ["Historical evidence", "Open a grievance to retrieve eligible, source-backed historical recommendations."],
} as const;

export function CaseExplorer({ dep, view }: { dep: string; view: keyof typeof views }) {
  const [reference, setReference] = useState("");
  const [page, setPage] = useState(0);
  const result = useRead("/casework/departments/" + dep + "/queue?" + new URLSearchParams({
    limit: "20", offset: String(page * 20), reference: reference.trim(),
  }), queue);
  const [title, subtitle] = views[view];
  return <>
    <div className="officer-heading"><div><h1>{title}</h1><p>{subtitle}</p></div></div>
    <Panel title="Find a case">
      <label>Tracking reference<input maxLength={64} value={reference} onChange={(event) => {
        setReference(event.target.value); setPage(0);
      }} /></label>
      <Notice error={result.error} />
      {result.isPending && <p role="status">Loading authorized cases…</p>}
      {result.data?.items.length === 0 && <p className="empty">No cases match this reference.</p>}
      <div className="explorer-list">{result.data?.items.map(row =>
        <Link key={row.id} to={"/cases/" + row.id + (view === "work-orders" ? "#case-work-orders" : "?view=" + view)}>
          <strong className="record-id">{row.reference}</strong>
          <span className="product-status" data-state={row.status}>{pretty(row.status)}</span><ArrowRight size={16} />
        </Link>)}</div>
      <Pager page={page} set={setPage} more={result.data?.items.length === 20} />
    </Panel>
  </>;
}

const slaPage = z.object({
  items: slaView.extend({ grievance_id: z.uuid(), reference: z.string(), policy: z.object({priority: z.string(), days: z.number()}).nullable() }).array(),
  counts: z.record(z.string(), z.number()),
});

export function SlaBoard({ dep }: { dep: string }) {
  const [page, setPage] = useState(0);
  const [filter, setFilter] = useState("");
  const result = useRead("/departments/" + dep + "/sla?limit=20&offset=" + page * 20, slaPage);
  const rows = result.data?.items.filter(x => !filter || x.observed.state === filter) ?? [];
  return <>
    <div className="officer-heading"><div><h1>SLA monitor</h1><p>Review recorded deadlines and estimated risk for visible cases in your department.</p></div></div>
    {result.isSuccess && result.data && (
      <div className="metric-cards">{[
        ["On track", "on_track"], ["Approaching deadline", "approaching_deadline"], ["Breached", "breached"],
        ["Missing SLA data", "insufficient_information"],
      ].map(([title, key]) => <div className="metric-card" key={key}>{key === "breached" ? <ShieldAlert /> : <Clock3 />}
        <strong>{result.data?.counts[key] ?? 0}</strong><span>{title} · this page</span></div>)}</div>
    )}
    <Panel title="Case deadlines">
      <label>Deadline state on this page<select value={filter} onChange={(e) => setFilter(e.target.value)}>
        <option value="">All states</option>{["on_track","approaching_deadline","breached","insufficient_information","resolved_within_sla","resolved_after_sla"].map(s => <option key={s} value={s}>{pretty(s)}</option>)}
      </select></label>
      <Notice error={result.error} />
      {result.isError && (
        <div role="alert">
          <Button type="button" variant="outline" onClick={() => void result.refetch()}>
            Retry SLA check
          </Button>
        </div>
      )}
      {result.isPending && <p role="status">Loading SLA assessments…</p>}
      {result.isSuccess && !rows.length && <p className="empty">No visible assessments match this view.</p>}
      {!!rows.length && <div className="scroll"><table><thead><tr><th>Reference</th><th>Priority</th><th>Deadline</th><th>State</th><th>Estimated risk</th></tr></thead>
        <tbody>{rows.map(row => <tr key={row.grievance_id}>
          <td><Link className="record-id" to={"/cases/" + row.grievance_id + "?view=sla"}>{row.reference}</Link></td>
          <td>{row.policy?.priority ?? "—"}</td><td>{stamp(row.observed.deadline)}</td>
          <td><span className="product-status" data-state={row.observed.state === "breached" ? "reopened" : ""}>{pretty(row.observed.state)}</span></td>
          <td>{pretty(row.risk.band)}</td>
        </tr>)}</tbody></table></div>}
      <Pager page={page} set={setPage} more={result.data?.items.length === 20} />
    </Panel>
  </>;
}
