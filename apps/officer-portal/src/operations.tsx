import { useState } from "react";
import { BarChart3, Clock3, GitMerge, Inbox } from "lucide-react";
import { Link } from "react-router-dom";
import { z } from "zod";
import { api } from "./api";
import { Notice, Pager, Panel, pretty, stamp, useAction, useRead } from "./ui";

const counts = z.record(z.string(), z.number().int().nonnegative());
const analytics = z.object({total:z.number(), status:counts, priority:counts, resolutions:counts,
  active_breaches:z.number(), overdue:z.number(), reviewed_groups:z.number()});
const observation = z.object({
  id: z.uuid(), reference: z.string(), category: z.string(),
  locality: z.string(), taluka: z.string(), submitted: z.string(),
});
const recurrence = z.object({
  items: z.array(z.object({ evidence: z.tuple([observation, observation]) })),
  sample_limited: z.boolean(),
});

function RecurringIssues({ dep }: { dep: string }) {
  const result = useRead("/casework/departments/" + dep + "/recurrence", recurrence);
  return <Panel title="Possible recurring issues">
    <Notice error={result.error} />
    {result.isPending && <p role="status">Checking recorded cases…</p>}
    {result.data?.sample_limited && <p>Showing patterns in the 250 most recent eligible reports.</p>}
    {result.data?.items.length === 0 && <p>No recurrence candidates met the evidence criteria.</p>}
    {result.data?.items.map(({ evidence: [earlier, later] }) => (
      <article key={later.id}>
        <h3>{later.category} · {later.locality}, {later.taluka}</h3>
        <ul>{[earlier, later].map(row => <li key={row.id}>
          <Link to={"/cases/" + row.id}>{row.reference}</Link>{" · "}
          {row.submitted.slice(0, 10)}{" · "}{row.locality}, {row.taluka}
        </li>)}</ul>
        <p>The second report arrived at least 30 days after the first and after a recorded resolution.
          The issue may have returned or may have a separate cause. A preventive inspection can check
          whether the reports refer to the same asset and whether an underlying problem remains.</p>
      </article>
    ))}
  </Panel>;
}
function Bars({rows}: {rows: [string, number][]}) {
  const max = Math.max(1, ...rows.map(([, n]) => n));
  return rows.length ? <div className="bar-list">{rows.map(([name, n]) =>
    <div className="bar-row" key={name}><span>{name}</span><strong>{n}</strong>
    <div className="bar-track" aria-hidden="true"><i style={{width: `${n / max * 100}%`}} /></div></div>
  )}</div> : <p className="muted">No recorded events in this scope.</p>;
}
export function Analytics({dep}:{dep:string}) {
  const q = useRead("/casework/departments/"+dep+"/analytics", analytics);
  const totals=useRead("/casework/department-totals",z.array(z.object({code:z.string(),department:z.string(),count:z.number()})));
  return <>
    <div className="officer-heading"><div><h1>Department analytics</h1><p>Operational counts from the cases this account is allowed to see.</p></div>
      <Link className="officer-heading-link" to="/officer/sla">Open SLA monitor</Link></div>
    <Notice error={q.error}/>
    {q.isPending && <p role="status">Loading department figures…</p>}
    <div className="metric-cards">{([
      [Inbox, "Visible grievances", q.data?.total], [Clock3, "Open cases past deadline", q.data?.overdue],
      [BarChart3, "Active breach alerts", q.data?.active_breaches], [GitMerge, "Reviewed duplicate groups", q.data?.reviewed_groups],
    ] as const).map(([Icon,title,value]) => <div className="metric-card" key={title}><Icon /><strong>{value ?? "—"}</strong><span>{title}</span></div>)}</div>
    <div className="chart-grid mt-4">
      {q.data && Object.entries({"Status distribution":q.data.status,"Priority levels":q.data.priority,
        "Resolutions by date (UTC)":q.data.resolutions}).map(([title,rows]) => <Panel key={title} title={title}>
          <Bars rows={Object.entries(rows).map(([name,n]) => [pretty(name), n])} />
        </Panel>)}
      <Panel title="Complaints by department"><Notice error={totals.error}/>
        {totals.isPending && <p role="status">Loading department totals…</p>}
        {totals.data && <Bars rows={totals.data.map(d => [d.code + " · " + d.department, d.count])} />}
      </Panel>
    </div>
    <RecurringIssues dep={dep} />
    </>;
}

const item = z.object({id:z.uuid(),reference:z.string(),version:z.number(),submitted:z.string(),requested_department:z.string().nullable(),delegated:z.boolean()});
const reviewer = z.object({officer:z.uuid(), department:z.uuid(), label:z.string()});
export function Intake() {
  const [page,setPage]=useState(0), [selected,setSelected]=useState(""), [target,setTarget]=useState(""),
    [ack,setAck]=useState(false), a=useAction(), q=useRead("/casework/intake?offset="+page*25,item.array()),
    staff=useRead("/casework/intake-reviewers",reviewer.array());
  const row=q.data?.find(x=>x.id===selected), person=staff.data?.find(x=>x.department+"/"+x.officer===target);
  return <><h1>Initial review</h1><p>Confirmed submissions awaiting department routing. Complaint text and citizen identity stay sealed.</p>
    <Notice error={q.error??staff.error??a.error}/>{q.isPending && <p role="status">Loading submissions…</p>}
    {q.data && <Panel title="Awaiting routing">{q.data.length===0 && <p>No submissions awaiting routing.</p>}
      {q.data.map(x=><article key={x.id}><strong>{x.reference}</strong><p>{stamp(x.submitted)} · {x.requested_department ?? "No citizen referral"} · {x.delegated?"Reviewer designated":"Awaiting designation"}</p>
        {!x.delegated && <button onClick={()=>{setSelected(x.id);setTarget("");setAck(false);}}>Designate reviewer for {x.reference}</button>}</article>)}
      <Pager page={page} set={n=>{setPage(n);setSelected("");}} more={q.data.length===25}/></Panel>}
    {row && !row.delegated && <Panel title={"Designate reviewer · "+row.reference}>
      <p>Use a verified referral to choose the responsible department. Designation grants protected review for this case only.</p>
      <label>Department duty reviewer<select value={target} onChange={e=>{setTarget(e.target.value);setAck(false);}}>
        <option value="">Select a reviewer</option>{staff.data?.map(p=><option key={p.department+"/"+p.officer} value={p.department+"/"+p.officer}>{p.label}</option>)}</select></label>
      <p>If the department is absent, its duty reviewer needs local owner provisioning.</p>
      <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I verified the department and authorize this reviewer to handle sensitive and identity-hidden material for this reference.</label>
      <button disabled={!ack||!person||a.busy||a.uncertain} onClick={()=>person && a.act(async()=>{
        await api("/casework/intake/"+row.id+"/delegate",z.object({delegated:z.literal(true)}),{method:"POST",
          body:{department:person.department,officer:person.officer,version:row.version,protected_review:ack}});
        setSelected(""); setAck(false);
      })}>Confirm designation</button></Panel>}</>;
}

