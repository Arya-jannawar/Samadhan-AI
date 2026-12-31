import { useState } from "react";
import { BarChart3, Clock3, GitMerge, Inbox } from "lucide-react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { z } from "zod";
import { api } from "./api";
import { Button } from "./components/ui/button";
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

const item = z.object({
  id: z.uuid(),
  reference: z.string(),
  version: z.number(),
  submitted: z.string(),
  requested_department: z.string().nullable(),
  delegated: z.boolean(),
  designated_reviewer: z.string().nullable().optional(),
  review_state: z.string().optional(),
});
const reviewer = z.object({officer:z.uuid(), department:z.uuid(), label:z.string()});
const intakeDetail = z.object({
  id: z.uuid(),
  reference: z.string(),
  status: z.string(),
  version: z.number(),
  submitted: z.string(),
  awaiting_initial_routing: z.boolean(),
  priority: z.string(),
  suggested_category: z.string().nullable(),
  suggested_department: z.string().nullable(),
  delegated: z.boolean(),
  designated_reviewer: z.string().nullable(),
  review_state: z.string(),
  protected: z.boolean(),
  sealed: z.boolean(),
  complaint_text: z.string().nullable(),
  citizen_identity_sealed: z.boolean(),
  locality: z.string().nullable(),
  taluka: z.string().nullable(),
  categories: z.array(
    z.object({
      id: z.uuid(),
      name: z.string(),
      department_id: z.uuid(),
      department_name: z.string(),
    }),
  ),
});

export function Intake() {
  const loc = useLocation(),
    [page,setPage]=useState(0), [selected,setSelected]=useState(""), [target,setTarget]=useState(""),
    [ack,setAck]=useState(false),
    [banner, setBanner] = useState(
      () => ((loc.state as { notice?: string } | null)?.notice ?? ""),
    ),
    a=useAction(), q=useRead("/casework/intake?offset="+page*25,item.array()),
    staff=useRead("/casework/intake-reviewers",reviewer.array());
  const row=q.data?.find(x=>x.id===selected), person=staff.data?.find(x=>x.department+"/"+x.officer===target);
  return <><h1>Initial review</h1><p>Confirmed submissions awaiting department routing. Complaint text and citizen identity stay sealed.</p>
    {banner && <p className="notice" role="status">{banner}</p>}
    <Notice error={q.error??staff.error??a.error}/>{q.isPending && <p role="status">Loading submissions…</p>}
    {q.data && <Panel title="Awaiting routing">{q.data.length===0 && <p>No submissions awaiting routing.</p>}
      {q.data.map(x=><article key={x.id}>
        <Link to={"/intake/"+x.id}><strong>{x.reference}</strong></Link>
        <p>{stamp(x.submitted)} · {x.requested_department ?? "No citizen referral"} · {x.review_state ?? (x.delegated?"Reviewer designated":"Awaiting initial routing")}{x.designated_reviewer ? ` (${x.designated_reviewer})` : ""}</p>
        <div className="actions">
          <Link className="button" to={"/intake/"+x.id}>Open review</Link>
          {!x.delegated && <button type="button" onClick={()=>{setSelected(x.id);setTarget("");setAck(false);}}>Designate reviewer for {x.reference}</button>}
        </div>
      </article>)}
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
        setBanner(`Designated ${person.label} for ${row.reference}.`);
        setSelected(""); setAck(false);
        await q.refetch();
      })}>Confirm designation</button></Panel>}</>;
}

export function IntakeReview() {
  const { id } = useParams(),
    nav = useNavigate(),
    a = useAction(),
    q = useRead("/casework/intake/" + encodeURIComponent(id ?? ""), intakeDetail),
    staff = useRead("/casework/intake-reviewers", reviewer.array()),
    [action, setAction] = useState<"route" | "clarify" | "reject">("route"),
    [category, setCategory] = useState(""),
    [reason, setReason] = useState(""),
    [target, setTarget] = useState(""),
    [ack, setAck] = useState(false),
    [statusMsg, setStatusMsg] = useState("");
  const person = staff.data?.find((p) => p.department + "/" + p.officer === target);

  return (
    <>
      <Link className="text-sm font-medium text-gov-blue hover:underline" to="/intake">
        ← Back to Initial review
      </Link>
      <Notice error={q.error ?? staff.error ?? a.error} />
      {q.isPending && <p role="status">Loading initial review…</p>}
      {statusMsg && <p className="notice" role="status">{statusMsg}</p>}
      {q.data && (
        <>
          <div className="officer-heading">
            <div>
              <p className="product-kicker">Initial review</p>
              <h1 className="case-reference">{q.data.reference}</h1>
            </div>
            <span className="product-status" data-state={q.data.status} role="status">
              {q.data.awaiting_initial_routing ? "Awaiting initial routing" : pretty(q.data.status)}
            </span>
          </div>
          <div className="case-columns">
            <div className="case-column">
              <Panel title="Initial review details">
                <dl>
                  {[
                    ["Status", q.data.awaiting_initial_routing ? "Awaiting initial routing" : pretty(q.data.status)],
                    ["Priority", q.data.priority],
                    ["Suggested category", q.data.suggested_category ?? "Unclassified"],
                    ["Suggested department", q.data.suggested_department ?? "Awaiting selection"],
                    ["Current reviewer", q.data.designated_reviewer ?? "Unassigned"],
                    ["Review state", q.data.review_state],
                    ["Submitted", stamp(q.data.submitted)],
                  ].map(([k, v]) => (
                    <div key={k}>
                      <dt>{k}</dt>
                      <dd>{v}</dd>
                    </div>
                  ))}
                </dl>
                <h3>Complaint</h3>
                {q.data.sealed ? (
                  <p className="muted" role="status">
                    Complaint text and citizen identity remain sealed. Only an authorized designated reviewer may view protected details.
                  </p>
                ) : (
                  <>
                    <p>{q.data.complaint_text ?? "No complaint text provided."}</p>
                    <p className="muted">Citizen identity remains sealed.</p>
                  </>
                )}
              </Panel>
            </div>

            <div className="case-column">
              {q.data.awaiting_initial_routing && (
                <Panel title="Initial routing actions">
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      void a.act(async () => {
                        const res = await api(
                          "/casework/intake/" + q.data!.id + "/decision",
                          z.object({
                            status: z.string(),
                            version: z.number(),
                            department_name: z.string().nullable().optional(),
                          }),
                          {
                            method: "POST",
                            body: {
                              action,
                              version: q.data!.version,
                              ...(action === "route" ? { category } : {}),
                              reason,
                            },
                          },
                        );
                        if (action === "route") {
                          nav("/intake", {
                            state: {
                              notice: `Routed ${q.data!.reference} to ${res.department_name ?? "selected department"}.`,
                            },
                          });
                        } else if (action === "reject") {
                          nav("/intake", {
                            state: {
                              notice: `Rejected invalid report ${q.data!.reference}.`,
                            },
                          });
                        } else {
                          setStatusMsg("Clarification request recorded.");
                          setReason("");
                          await q.refetch();
                        }
                      });
                    }}
                  >
                    <label>
                      Action
                      <select
                        value={action}
                        onChange={(e) => setAction(e.target.value as "route" | "clarify" | "reject")}
                      >
                        <option value="route">Route to a department</option>
                        <option value="clarify">Request clarification</option>
                        <option value="reject">Reject invalid report</option>
                      </select>
                    </label>
                    {action === "route" && (
                      <label>
                        Department & category
                        <select required value={category} onChange={(e) => setCategory(e.target.value)}>
                          <option value="">Select category</option>
                          {q.data.categories.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name}
                            </option>
                          ))}
                        </select>
                      </label>
                    )}
                    <label>
                      {action === "clarify" ? "Clarification request" : "Reason"}
                      <textarea
                        required
                        rows={3}
                        maxLength={2000}
                        value={reason}
                        onChange={(e) => setReason(e.target.value)}
                      />
                    </label>
                    <Button disabled={a.busy || a.uncertain || (action === "route" && !category) || !reason.trim()}>
                      {action === "route"
                        ? "Route case"
                        : action === "clarify"
                          ? "Send clarification request"
                          : "Reject report"}
                    </Button>
                  </form>
                </Panel>
              )}

              {q.data.awaiting_initial_routing && !q.data.delegated && (
                <Panel title="Designate reviewer">
                  <p className="muted">
                    Separate action: designate a department reviewer to handle protected details for this case.
                  </p>
                  <label>
                    Department duty reviewer
                    <select
                      value={target}
                      onChange={(e) => {
                        setTarget(e.target.value);
                        setAck(false);
                      }}
                    >
                      <option value="">Select a reviewer</option>
                      {staff.data?.map((p) => (
                        <option key={p.department + "/" + p.officer} value={p.department + "/" + p.officer}>
                          {p.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={ack}
                      onChange={(e) => setAck(e.target.checked)}
                    />
                    <span>I verified the department and authorize this reviewer to handle sensitive and identity-hidden material for this reference.</span>
                  </label>
                  <Button
                    type="button"
                    variant="outline"
                    disabled={!ack || !person || a.busy || a.uncertain}
                    onClick={() =>
                      person &&
                      void a.act(async () => {
                        await api(
                          "/casework/intake/" + q.data!.id + "/delegate",
                          z.object({ delegated: z.literal(true) }),
                          {
                            method: "POST",
                            body: {
                              department: person.department,
                              officer: person.officer,
                              version: q.data!.version,
                              protected_review: ack,
                            },
                          },
                        );
                        nav("/intake", {
                          state: {
                            notice: `Designated ${person.label} for ${q.data!.reference}.`,
                          },
                        });
                      })
                    }
                  >
                    Confirm designation
                  </Button>
                </Panel>
              )}
            </div>
          </div>
        </>
      )}
    </>
  );
}

