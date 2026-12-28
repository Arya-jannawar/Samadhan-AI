import { Button } from "./components/ui/button";
import { useState } from "react";
import { Link } from "react-router-dom";
import { detail, queue } from "./contracts";
import { z } from "zod";
import { api, ApiError } from "./api";
import { Notice, Panel, pretty, stamp, useAction, useRead } from "./ui";
const num = z.number().finite(),
  candidate = z.object({
    pair_id: z.uuid(),
    other_grievance_id: z.uuid(),
    version: num,
    similarity: z.object({
      score: num,
      semantic: num,
      category: num,
      locality: num.nullable(),
      taluka: num.nullable(),
      temporal: num,
      reasons: z.string().array(),
    }),
  });
const ranking = z.object({
  status: z.enum(["candidates", "insufficient_information", "unavailable"]),
  candidates: candidate.array().max(20),
});
const view = z.object({
  observed: z.object({
    state: z.string(),
    deadline: z.string().nullable(),
    elapsed_seconds: num.nullable(),
    remaining_seconds: num.nullable(),
  }),
  risk: z.object({
    band: z.string(),
    score: num.nullable(),
    factors: z.record(z.string(), num),
  }),
  history: z
    .object({
      completed: num,
      median_seconds: num.nullable(),
      p90_seconds: num.nullable(),
    })
    .nullable(),
});
const proposal = z.object({
  grievance_id: z.uuid(),
  id: z.uuid(),
  version: num,
  state: z.string(),
  reason: z.string(),
});
const recommendation = z.object({
  status: z.enum(["advisory", "insufficient_evidence", "unavailable"]),
  supporting_ids: z.uuid().array().max(3),
  suggestion: z.literal("review_validated_precedents").nullable(),
  evidence_summary: z.literal("validated_historical_records").nullable(),
  provenance: z.literal("deterministic_local"),
  human_review_required: z.literal(true),
  limitations: z
    .enum([
      "similarity_unverified",
      "resolution_data_unavailable",
      "human_review_required",
    ])
    .array(),
});
const verifiedRecommendation = recommendation.refine(
  (r) =>
    new Set(r.supporting_ids).size === r.supporting_ids.length &&
    (r.status === "advisory") === (r.suggestion !== null) &&
    (r.evidence_summary !== null) === r.supporting_ids.length > 0 &&
    (r.status !== "advisory" || r.supporting_ids.length > 0) &&
    (r.status !== "unavailable" || r.supporting_ids.length === 0),
);
const pair = z.object({
  pair_id: z.uuid(),
  version: num,
  state: z.string(),
  members: z.uuid().array(),
});
const member = z.object({
  grievance_id: z.uuid(),
  version: num.int().positive(),
});
const group = z.object({
  group_id: z.uuid(),
  version: num,
  state: z.string(),
  members: member.array(),
});
const relationship = z.union([pair, group]);
export const slaView = view;

export function Intelligence({
  gid,
  dep,
  proposals,
  defaultTab = "Historical evidence",
}: {
  gid: string;
  dep: string;
  proposals: string[];
  defaultTab?: string;
}) {
  const [tab, setTab] = useState(defaultTab);
  return (
    <Panel title="Decision support">
      <div className="tabs">
        {["Historical evidence", "Duplicate review", "SLA and escalation"].map(
          (v) => (
            <Button aria-pressed={tab === v} key={v} onClick={() => setTab(v)}>
              {v}
            </Button>
          ),
        )}
      </div>
      {tab === "Historical evidence" ? (
        <Evidence gid={gid} />
      ) : tab === "Duplicate review" ? (
        <Duplicates gid={gid} dep={dep} />
      ) : tab ? (
        <Deadline gid={gid} proposals={proposals} />
      ) : null}
    </Panel>
  );
}
function Evidence({ gid }: { gid: string }) {
  const a = useAction(),
    [r, setRecommendation] = useState<z.infer<typeof recommendation>>();
  return (
    <>
      <p>
        Only authorized, receipt-backed historical evidence may be released.
      </p>
      <Button
        disabled={a.busy || a.uncertain}
        onClick={() => {
          setRecommendation(undefined);
          void a.act(async () =>
            setRecommendation(
              await api(
                "/grievances/" + gid + "/recommendations",
                verifiedRecommendation,
                { method: "POST", body: { top_k: 3 } },
              ),
            ),
          );
        }}
      >
        Request advisory
      </Button>
      {a.error instanceof ApiError && a.error.status === 503 ? (
        <p role="alert">Historical evidence release is unavailable.</p>
      ) : (
        <Notice error={a.error} />
      )}
      {r && (
        <>
          <p>{pretty(r.status)} · Human review required</p>
          {r.suggestion && <p>Review the validated historical precedents.</p>}
          {r.supporting_ids.map((id) => (
            <p key={id}>Historical reference {id}</p>
          ))}
          <p>{r.limitations.map(pretty).join(" · ")}</p>
        </>
      )}
    </>
  );
}
function Duplicates({ gid, dep }: { gid: string; dep: string }) {
  const url = "/grievances/" + gid + "/duplicate-candidates",
    list = useRead(url, ranking),
    a = useAction(),
    [item, setRelationship] = useState<z.infer<typeof relationship>>(),
    [id, setId] = useState(""),
    [groups, setGroups] = useState<z.infer<typeof group>[] | null>(null),
    [roster, setRoster] = useState(""),
    [ack, setConfirmed] = useState(false);
  function run(fn: () => Promise<void>) {
    if (ack) {
      setConfirmed(false);
      void a.act(fn);
    }
  }
  return (
    <>
      <Notice error={list.error ?? a.error} />
      <p>Pair decisions preserve both cases and their individual deadlines.</p>
      <label className="check">
        <input
          type="checkbox"
          checked={ack}
          onChange={(e) => setConfirmed(e.target.checked)}
        />
        Confirm the next review action
      </label>
      <fieldset disabled={a.busy || a.uncertain}>
        <Button
          disabled={!ack}
          onClick={() =>
            run(async () => {
              await api(url, ranking, { method: "POST", body: { top_k: 10 } });
            })
          }
        >
          Assess candidates
        </Button>
        {list.data?.candidates.length === 0 && <p>No current candidates.</p>}
        {list.data?.candidates.map((c) => (
          <article key={c.pair_id}>
            <Comparison dep={dep} gid={gid} other={c.other_grievance_id} />
            <p>
              {Object.entries(c.similarity)
                .map(
                  ([k, v]) =>
                    k +
                    ": " +
                    (Array.isArray(v) ? v.join(", ") : (v ?? "unavailable")),
                )
                .join(" · ")}
            </p>
            {["accept", "reject"].map((d) => (
              <Button
                key={d}
                disabled={!ack}
                onClick={() =>
                  run(async () =>
                    setRelationship(
                      await api(
                        "/duplicate-pairs/" + c.pair_id + "/review",
                        pair,
                        {
                          method: "POST",
                          body: {
                            decision: d,
                            reason:
                              d === "accept"
                                ? "same_incident"
                                : "different_incident",
                            version: c.version,
                          },
                        },
                      ),
                    ),
                  )
                }
              >
                {d} pair
              </Button>
            ))}
          </article>
        ))}
        <button onClick={() => void a.act(async () => {
          setGroups(null);
          setGroups(await api("/casework/cases/" + gid + "/reviewed-groups", group.array().max(20)));
        })}>Find reviewed groups for this case</button>
        {groups && <div aria-live="polite">
          {groups.length === 0 && <p>No current reviewed groups.</p>}
          {groups.map(g => <button key={g.group_id} onClick={() => {
            setId(g.group_id); setRelationship(g);
          }}>View group of {g.members.length} cases</button>)}
        </div>}
        <label>
          Pair or group ID
          <input
            value={id}
            onChange={(e) => {
              setId(e.target.value);
              setRelationship(undefined);
            }}
          />
        </label>
        <Button
          disabled={!z.uuid().safeParse(id).success}
          onClick={() =>
            void a.act(async () =>
              setRelationship(
                await api("/duplicate-groups/" + id, relationship),
              ),
            )
          }
        >
          Inspect membership
        </Button>
        {item && (
          <>
            <p>
              {item.state} · Version {item.version}
            </p>
            <ul>
              {item.members.map((m) => (
                <li key={typeof m === "string" ? m : m.grievance_id}>
                  {typeof m === "string"
                    ? m
                    : m.grievance_id + " · v" + m.version}
                </li>
              ))}
            </ul>
            <Button
              disabled={!ack}
              onClick={() =>
                run(async () =>
                  setRelationship(
                    await api(
                      "/duplicate-groups/" +
                        ("group_id" in item ? item.group_id : item.pair_id) +
                        "/withdraw",
                      relationship,
                      {
                        method: "POST",
                        body: {
                          version: item.version,
                          reason: "incorrect_link",
                        },
                      },
                    ),
                  ),
                )
              }
            >
              Withdraw incorrect link
            </Button>
          </>
        )}
        <label>
          Reviewed group members (one case UUID and current version per line)
          <textarea
            value={roster}
            onChange={(e) => setRoster(e.target.value)}
          />
        </label>
        <Button
          disabled={!ack}
          onClick={() =>
            run(async () => {
              const members = member
                .array()
                .min(3)
                .max(8)
                .parse(
                  roster
                    .trim()
                    .split(/\n/)
                    .map((line) => {
                      const [grievance_id, v] = line.trim().split(/\s+/);
                      return { grievance_id, version: Number(v) };
                    }),
                );
              setRelationship(
                await api("/duplicate-groups", group, {
                  method: "POST",
                  body: { members, reason: "same_incident" },
                }),
              );
            })
          }
        >
          Assemble reviewed group
        </Button>
      </fieldset>
    </>
  );
}
function Deadline({ gid, proposals }: { gid: string; proposals: string[] }) {
  const url = "/grievances/" + gid + "/sla",
    v = useRead(url, view),
    a = useAction(),
    [p, setProposal] = useState<z.infer<typeof proposal>>(),
    [id, setId] = useState(""),
    [ack, setConfirmed] = useState(false),
    [result, setResult] = useState("");
  function inspectProposal(next: z.infer<typeof proposal>) {
    setConfirmed(false);
    setProposal(undefined);
    if (next.grievance_id !== gid) throw new ApiError(404);
    setProposal(next);
  }
  return (
    <>
      <Notice error={a.error ?? v.error} />
      {v.data && (
        <>
          <h3>{pretty(v.data.observed.state)}</h3>
          <p>
            Deadline {stamp(v.data.observed.deadline)} · Elapsed{" "}
            {v.data.observed.elapsed_seconds ?? "—"} s · Remaining{" "}
            {v.data.observed.remaining_seconds ?? "—"} s
          </p>
          <p>
            Advisory heuristic risk · {v.data.risk.band} ·{" "}
            {v.data.risk.score ?? "Unavailable"}
          </p>
          <p>
            {Object.entries(v.data.risk.factors)
              .map(([k, n]) => pretty(k) + " " + n)
              .join(" · ")}
          </p>
          <p>
            {v.data.history
              ? "Historical completed cases " +
                v.data.history.completed +
                " · Median seconds " +
                (v.data.history.median_seconds ?? "—")
              : "Historical duration statistics unavailable."}
          </p>
        </>
      )}
      <fieldset disabled={a.busy || a.uncertain}>
        <Button
          onClick={() =>
            void a.act(async () => {
              await api(url + "/assessments", view, { method: "POST" });
            })
          }
        >
          Record assessment
        </Button>
        <Button
          onClick={() =>
            void a.act(async () =>
              inspectProposal(
                await api(url + "/escalations", proposal, { method: "POST" }),
              ),
            )
          }
        >
          Propose escalation
        </Button>
        {proposals.map((pid) => (
          <Button
            key={pid}
            onClick={() =>
              void a.act(async () =>
                inspectProposal(await api("/sla/escalations/" + pid, proposal)),
              )
            }
          >
            Review pending proposal {pid}
          </Button>
        ))}
        <label>
          Existing proposal ID
          <input
            value={id}
            onChange={(e) => {
              setId(e.target.value);
              setProposal(undefined);
              setConfirmed(false);
            }}
          />
        </label>
        <Button
          disabled={!z.uuid().safeParse(id).success}
          onClick={() =>
            void a.act(async () =>
              inspectProposal(await api("/sla/escalations/" + id, proposal)),
            )
          }
        >
          Inspect proposal
        </Button>
        {p && (
          <>
            <p>
              {pretty(p.state)} · {pretty(p.reason)} · {p.id}
            </p>
            <label className="check">
              <input
                type="checkbox"
                checked={ack}
                onChange={(e) => setConfirmed(e.target.checked)}
              />
              Confirm supervisor decision
            </label>
            {["accept", "reject"].map((d) => (
              <Button
                key={d}
                disabled={!ack || p.state !== "pending"}
                onClick={() =>
                  void a.act(async () => {
                    setConfirmed(false);
                    const r = await api(
                      "/sla/escalations/" + p.id + "/review",
                      z.object({
                        delivery: z.literal("not_dispatched"),
                        action: z.string(),
                      }),
                      {
                        method: "POST",
                        body: {
                          version: p.version,
                          decision: d,
                          reason:
                            d === "accept"
                              ? "supervisor_review_needed"
                              : "not_warranted",
                        },
                      },
                    );
                    setResult(
                      pretty(r.action) + " · No notification dispatched",
                    );
                    setProposal(undefined);
                  })
                }
              >
                {d} escalation
              </Button>
            ))}
          </>
        )}
        <p role="status">{result}</p>
      </fieldset>
    </>
  );
}
export function Workflow({dep}:{dep:string}) {
  const base="/casework/departments/"+dep,
    [reference,setReference]=useState(""), [resource,setResource]=useState(""), start=useAction(),
    cases=useRead(base+"/queue?limit=20&reference="+encodeURIComponent(reference),queue),
    runs=useRead(base+"/runs",z.array(z.object({run:z.uuid(),resource:z.uuid(),reference:z.string(),
      started:z.string().nullable(),outcome:z.string(),gate:z.string().nullable()}))),
    [id, setRun] = useState(""),
    [page, setPage] = useState(0),
    [node, setNode] = useState(""),
    events = useRead(
      "/casework/runs/" +
        id +
        "/events?limit=10&offset=" +
        10 * page +
        (node ? "&node=" + node : ""),
      z
        .object({
          run: z.uuid(),
          correlation: z.uuid(),
          node: z.string(),
          handoff: z.string(),
          tool: z.string().nullable(),
          execution:z.enum(["local","human","provider_configured"]).optional(), started: z.string(), finished:z.string().optional(), reason:z.string().nullable().optional(),
          outcome: z.string(),
          retry: num,
          error: z.string().nullable(),
        })
        .array(),
      !!id,
    ),
    status = useRead(
      "/workflows/" + id,
      z.object({ outcome: z.string(), gate: z.string().nullable() }),
      !!id,
    );
  return (
    <>
      <h1>Workflow monitor</h1>
      <Panel title="Local workflow events">
        <p>Inspect your retained executions for this department. Runs expire after 15 minutes or a server restart.</p>
        <Notice error={runs.error ?? cases.error ?? start.error}/>
        <button onClick={()=>void runs.refetch()}>Refresh runs</button>
        {runs.data?.length===0 && <p>No retained authorized runs.</p>}
        {runs.data?.map(r=><article key={r.run}><Link to={"/cases/"+r.resource}>{r.reference}</Link>
          <p>{stamp(r.started)} · {pretty(r.outcome)} · {r.gate ? pretty(r.gate) : "No review gate"}</p>
          <button onClick={()=>{setRun(r.run);setPage(0);setNode("");}}>Inspect execution</button></article>)}
        <label>Find a grievance by reference<input value={reference} onChange={e=>{setReference(e.target.value);setResource("");}}/></label>
        <label>Grievance<select value={resource} onChange={e=>setResource(e.target.value)}>
          <option value="">Select a case</option>{cases.data?.items.map(c=><option key={c.id} value={c.id}>{c.reference}</option>)}</select></label>
        <button disabled={!resource || start.busy || start.uncertain} onClick={()=>start.act(async()=>{
          const r=await api("/workflows",z.object({run:z.uuid()}),{method:"POST",body:{kind:"grievance",resource}});
          setRun(r.run);setPage(0);setNode("");
        })}>Start case workflow</button>
        <Notice error={events.error ?? status.error} />
        {status.data && (
          <p>
            {status.data.outcome} · {status.data.gate ?? "No interruption"}
          </p>
        )}
        {id && (
          <label>
            Node filter
            <select
              value={node}
              onChange={(e) => {
                setNode(e.target.value);
                setPage(0);
              }}
            >
              <option value="">All nodes</option>
              {[
                "privacy",
                "intake",
                "classification",
                "rag",
                "duplicate",
                "sla",
                "human",
                "finish",
              ].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        )}
        {events.data && <ol className="run-timeline">{events.data.map((e, i) => {
          const elapsed = e.finished ? Date.parse(e.finished) - Date.parse(e.started) : NaN;
          return <li key={e.correlation + ":" + i}>
            <div><b>{pretty(e.node)} → {pretty(e.handoff)}</b><span className="product-status">{pretty(e.outcome)}</span></div>
            <small>{stamp(e.started)}{Number.isFinite(elapsed) ? " · " + Math.max(0, elapsed) + " ms" : ""}</small>
            <p>{e.tool ? pretty(e.tool) : "No tool"} · {e.execution === "human" ? "Human decision" : e.execution === "provider_configured" ? "Provider configured" : "Local execution"}</p>
            <details><summary>Event details</summary><p>{e.reason ?? "No review decision"} · Retry {e.retry}{e.error ? " · " + e.error : ""}</p><code>{e.correlation}</code></details>
          </li>;
        })}</ol>}
        {events.data && (
          <div className="pager">
            <Button disabled={!page} onClick={() => setPage(page - 1)}>
              Previous
            </Button>
            <Button
              disabled={events.data.length < 10 || page >= 999}
              onClick={() => setPage(page + 1)}
            >
              Next
            </Button>
          </div>
        )}
      </Panel>
    </>
  );
}

function Comparison({
  dep,
  gid,
  other,
}: {
  dep: string;
  gid: string;
  other: string;
}) {
  const [open, setOpen] = useState(false),
    base = "/casework/departments/" + dep + "/cases/",
    a = useRead(base + gid, detail, open),
    b = useRead(base + other, detail, open);
  return (
    <>
      <Button onClick={() => setOpen(!open)} aria-expanded={open}>
        Compare individual cases
      </Button>
      {open && (
        <>
          <Notice error={a.error ?? b.error} />
          {a.data && b.data && (
            <div className="compare">
              {[a.data, b.data].map((r) => (
                <section key={r.id}>
                  <h3>{r.reference}</h3>
                  <p>{pretty(r.status)}</p>
                  <p>{r.statement ?? "Statement withheld"}</p>
                  <p>{r.locality ?? "Locality withheld or unavailable"}</p>
                </section>
              ))}
            </div>
          )}
        </>
      )}
    </>
  );
}
