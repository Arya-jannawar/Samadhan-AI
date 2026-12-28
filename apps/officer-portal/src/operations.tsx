import { useState } from "react";
import { z } from "zod";
import { api } from "./api";
import { Notice, Pager, Panel, pretty, stamp, useAction, useRead } from "./ui";

const counts = z.record(z.string(), z.number().int().nonnegative());
const analytics = z.object({total:z.number(), status:counts, priority:counts, resolutions:counts,
  active_breaches:z.number(), overdue:z.number(), reviewed_groups:z.number()});
export function Analytics({dep}:{dep:string}) {
  const q = useRead("/casework/departments/"+dep+"/analytics", analytics);
  const totals=useRead("/casework/department-totals",z.array(z.object({code:z.string(),department:z.string(),count:z.number()})));
  return <><h1>Department analytics</h1><Notice error={q.error}/>
    <Panel title="Complaints by department"><Notice error={totals.error}/><dl className="breakdown">
      {totals.data?.map(d=><div key={d.code}><dt>{d.code} · {d.department}</dt><dd>{d.count}</dd></div>)}</dl></Panel>
    {q.isPending && <p role="status">Loading department figures…</p>}
    {q.data && <><div className="metric-grid">{Object.entries({"Visible complaints":q.data.total,
      "Open cases past deadline":q.data.overdue, "Active breach alerts":q.data.active_breaches,"Reviewed duplicate groups":q.data.reviewed_groups}).map(([k,v])=>
      <section key={k}><h2>{k}</h2><strong>{v}</strong></section>)}</div>
      {Object.entries({"Status distribution":q.data.status,"Priority levels":q.data.priority,
        "Resolutions by date (UTC)":q.data.resolutions}).map(([k,rows])=><Panel key={k} title={k}>
        {Object.keys(rows).length ? <dl className="breakdown">{Object.entries(rows).map(([name,n])=>
          <div key={name}><dt>{pretty(name)}</dt><dd>{n}</dd></div>)}</dl>:<p>No recorded events in this scope.</p>}</Panel>)}</>}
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

