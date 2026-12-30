import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { api } from "./api";
import { Notice, Panel, stamp, useAction, useRead } from "./ui";
import { Button } from "./components/ui/button";

import { liveRule } from "./liveSchema";
const board = z.object({
  version: z.string(), offset: z.number(), now: z.string(), invalid: z.string().array(),
  log: z.object({version: z.string(), at: z.string()}).array(),
  items: liveRule.extend({id:z.uuid(),routed:z.boolean(),reference: z.string(), status: z.string(), submitted: z.string()}).array(),
});

export function PolicyFacts({rule}: {rule: z.infer<typeof liveRule>}) {
  return <section className="agent-policy">
    <h3>{rule.version} · {rule.code} · {rule.department} {rule.name}</h3>
    <p>{rule.owner} · Due {stamp(rule.deadline, "en")}</p>
    <p>{rule.review ? "Human review required" : "Eligible for review under existing safeguards"}
      {rule.protected && " · Identity protected"} · Evidence: {rule.evidence==="original"?"standard work note":rule.evidence==="before_after"?"before and after photos with independent approval":"officer note"}</p>
    <p>Supervisor {rule.hours[0]} h · Senior officer {rule.hours[1]} h · {rule.webhook}</p>
    {rule.urgent && <strong>Urgent · Review while awaiting a reply</strong>}
    {rule.reminder && <p>Citizen reminded. Awaiting a response.</p>}
    {rule.missing.length > 0 && <p>Requested details: {rule.missing.map(f => f.prompt).join(" · ")}</p>}
    <details><summary>Policy and escalation history</summary>
      <ol>{rule.events.map((e,i) => <li key={i}>{stamp(e.at,"en")} · {e.version} · {e.reason}
        <br/>{e.owner} · Due {stamp(e.deadline,"en")}</li>)}</ol>
    </details>
  </section>;
}

export function LivePolicy() {
  const query = useRead("/live", board), action = useAction();
  const [message, setMessage] = useState("");
  const [hours, setHours] = useState(24);
  const data = query.data;
  function send(path: string, body?: {offset:number}) {
    setMessage("");
    void action.act(async () => {
      const result = await api("/live/" + path, z.object({message:z.string()}), {method:"POST", body});
      setMessage(result.message);
    });
  }
  if (!data) return <Notice error={query.error}/>;
  const next = Number(data.version.slice(1)) + 1;
  return <>
    <h1>Live policy</h1>
    <Panel title={data.version + " active"}>
      <Notice error={action.error}/>
      <p>{data.log.map(entry => entry.version + " · " + stamp(entry.at,"en")).join(" → ")}</p>
      <fieldset disabled={action.busy}>
        {next <= 4 && <Button onClick={() => send("activate/V"+next)}>Activate V{next}</Button>}
        <Button onClick={() => send("activate/"+data.version)}>Repeat current import</Button>
        {next === 3 && <details><summary>Test invalid V3 updates</summary>
          {data.invalid.map(name => <Button key={name} onClick={() => send("activate/V3?invalid="+name)}>
            {name.replaceAll("_"," ")}</Button>)}
        </details>}
      </fieldset>
      <p role="status">{message}</p>
    </Panel>
    <Panel title="Simulated clock">
      <p>{stamp(data.now,"en")} · Advances all open cases in this lab.</p>
      <label>Hours to advance <input type="number" min="1" max="8760" value={hours}
        onChange={e => setHours(e.target.valueAsNumber)}/></label>
      <Button disabled={action.busy || !Number.isInteger(hours) || hours<1 || hours>8760}
        onClick={() => send("clock",{offset:data.offset+hours})}>Advance time</Button>
      <Button onClick={() => void query.refetch()}>Refresh cases</Button>
    </Panel>
    {data.items.length===0 && <p>Cases appear after service referral or classification.</p>}
    {data.items.map(row => <Panel key={row.reference} title={row.reference+" · "+row.status}>
      <p>Submitted {stamp(row.submitted,"en")}</p><PolicyFacts rule={row}/>
      {row.routed && row.protected && !["resolved","closed"].includes(row.status) &&
        <Button disabled={action.busy} onClick={()=>send("mandates/"+row.id)}>
          Authorize protected review for this case’s three duty levels
        </Button>}
    </Panel>)}
  </>;
}

const alerts = z.object({id:z.string().nullable(),department:z.string(),reference:z.string(),
  reason:z.string(),deadline:z.string()}).array();

export function LiveInbox({open}:{open:(dep:string,id:string|null)=>void}) {
  const query=useQuery({queryKey:["/live/inbox"],queryFn:()=>api("/live/inbox",alerts),refetchInterval:15000});
  if(!query.data?.length) return null;
  return <details>
    <summary>Staff notifications ({query.data.length})</summary>
    {query.data.map((item,i)=><p key={i}><Button onClick={()=>open(item.department,item.id)}>
      {item.reference}</Button> {item.reason} · Due {stamp(item.deadline,"en")}</p>)}
  </details>;
}
