import { Button } from "./components/ui/button";
import { Automation } from "./automation";
import { CaseTrace } from "./trace";
import { z } from "zod";
import { useContext, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  ClipboardList,
  Clock3,
  FolderOpen,
  Search,
  ShieldCheck,
} from "lucide-react";
import { detail, options, policyGate, queue, record } from "./contracts";
import { Intelligence, slaView } from "./intelligence";
import { api, session } from "./api";
import {
  Language,
  Notice,
  Pager,
  Panel,
  pretty,
  stamp,
  useAction,
  useRead,
  useText,
  useLabel,
} from "./ui";
const states = [
  "awaiting_human_review",
  "routed",
  "in_progress",
  "resolved",
  "closed",
  "reopened",
];
const policyReason: Record<z.infer<typeof policyGate>["reason"], string> = {
  awaiting_classification:
    "No approved category yet — master sheet classification required before automation.",
  restricted_category_policy:
    "Sensitive or identity-hiding flags apply. Autonomous case closure is forbidden.",
  routine_auto_resolution_candidate:
    "Category master marks this service as a routine auto-resolution candidate when gates pass.",
  human_review_queue:
    "Category policy requires human review before closure or auto-resolution.",
};
function AgentCockpit({
  row,
}: {
  row: z.infer<typeof detail>;
}) {
  const label = useLabel(),
    gid = row.id,
    sla = useRead(
      "/grievances/" + gid + "/sla",
      slaView,
      import.meta.env.VITE_PHASE10_LAB === "true",
    );
  return (
    <Panel title="Agent cockpit (policy · inference · SLA)">
      {row.policy && (
        <section className="agent-policy">
          <h3>{label("Category master policy gate")}</h3>
          <p>{policyReason[row.policy.reason]}</p>
          <ul>
            {[
              ["Human review", row.policy.human_review_required ? "Required" : "Not required"],
              ["Sensitive case", row.policy.sensitive === null ? "Unknown · protected" : row.policy.sensitive ? "Yes" : "No"],
              ["Identity hiding", row.policy.identity_hiding === null ? "Unknown · protected" : row.policy.identity_hiding ? "Yes" : "No"],
              [
                "Category permits consideration",
                row.policy.auto_resolution_allowed ? "Permitted by policy" : "Not permitted",
              ],
              [
                "Autonomous close",
                row.policy.auto_close_forbidden ? "Forbidden" : "Allowed only with explicit gates",
              ],
            ].map(([k, v]) => (
              <li key={k}>
                <strong>{k}:</strong> {v}
              </li>
            ))}
          </ul>
        </section>
      )}
      <section>
        <h3>{label("Local inference advisory")}</h3>
        {row.advisory?.state === "advisory" ? (
          <>
            <p className="verbatim">{row.advisory.summary}</p>
            <p>
              Sentiment: {row.advisory.sentiment ?? "Uncertain"} · Confidence:{" "}
              {row.advisory.confidence == null
                ? "Unavailable"
                : row.advisory.confidence.toFixed(2)}
            </p>
            <p className="muted">
              Model {row.advisory.model}. Uncalibrated tone score — not a verified fact.
            </p>
          </>
        ) : (
          <p>
            {row.advisory?.state === "policy_withheld"
              ? "Withheld by privacy or review policy."
              : "Inference unavailable for this case."}
          </p>
        )}
      </section>
      {import.meta.env.VITE_PHASE10_LAB === "true" && (
        <section>
          <h3>{label("SLA watch")}</h3>
          <Notice error={sla.error} />
          {sla.isPending && label("Loading")}
          {sla.data && (
            <p>
              {pretty(sla.data.observed.state)} · Risk {sla.data.risk.band}
              {sla.data.risk.score != null ? ` (${sla.data.risk.score})` : ""} ·
              Remaining {sla.data.observed.remaining_seconds ?? "—"} s
            </p>
          )}
          <p className="muted">
            Use Decision support below for RAG evidence, duplicate grouping and escalation.
          </p>
        </section>
      )}
    </Panel>
  );
}
export function Queue({ dep }: { dep: string }) {
  const [filters, setFilters] = useState<Record<string, string>>({}),
    [page, setPage] = useState(0),
    lang = useContext(Language),
    t = useText(),
    label = useLabel();
  const base = "/casework/departments/" + dep,
    q = useRead(
      base +
        "/queue?" +
        new URLSearchParams({
          ...Object.fromEntries(Object.entries(filters).filter(([, v]) => v)),
          limit: "20",
          offset: String(page * 20),
        }),
      queue,
    ),
    directories = useRead(base + "/options", options);
  const field = (k: string, v: string) => {
    setFilters({ ...filters, [k]: v });
    setPage(0);
  };
  return (
    <>
      <h1>{t("Case queue", "प्रकरण सूची", "प्रकरण सूची")}</h1>
      <div className="metrics">
        {(
          [
            [ClipboardList, "Review required", "awaiting_human_review"],
            [FolderOpen, "In progress", "in_progress"],
            [Clock3, "Approaching deadline", "approaching_deadline"],
            [ShieldCheck, "Resolved", "resolved"],
          ] as const
        ).map(([Icon, title, k]) => (
          <div key={k}>
            <Icon />
            <span>{label(title)}</span>
            <strong>{q.data ? (q.data.counts[k] ?? 0) : "—"}</strong>
          </div>
        ))}
      </div>
      <Panel
        title={t("Department cases", "विभागीय प्रकरण", "विभागाची प्रकरणे")}
      >
        <div className="filters">
          <label>
            <span>
              <Search size={15} />
              {label("Tracking reference")}
            </span>
            <input
              value={filters.reference ?? ""}
              onChange={(e) => field("reference", e.target.value)}
            />
          </label>
          {Object.entries({
            status: states,
            assignment: ["mine", "unassigned"],
            priority: ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
            sla: ["actual_breach", "approaching_deadline", "elevated_risk"],
            review: ["true", "false"],
          }).map(([key, values]) => (
            <label key={key}>
              {label(
                {
                  status: "Status",
                  assignment: "Assignment",
                  priority: "Priority",
                  sla: "SLA condition",
                  review: "Human review",
                }[key] ?? pretty(key),
              )}
              <select
                value={filters[key] ?? ""}
                onChange={(e) => field(key, e.target.value)}
              >
                <option value="">{label("All")}</option>
                {values.map((v) => (
                  <option key={v} value={v}>
                    {pretty(v)}
                  </option>
                ))}
              </select>
            </label>
          ))}
          <label>
            {label("Category")}
            <select onChange={(e) => field("category", e.target.value)}>
              <option value="">{label("All")}</option>
              {directories.data?.categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            {label("Submission date")}
            <input
              type="date"
              onChange={(e) => field("submitted", e.target.value)}
            />
          </label>
        </div>
        <Notice error={q.error} />
        {q.data && (
          <p className="totals">
            My assignments {q.data.counts.mine} · Unassigned{" "}
            {q.data.counts.unassigned} · Breaches{" "}
            {q.data.counts.actual_breach ?? 0} · Pending pairs{" "}
            {q.data.counts.pending_pairs} · Pending escalations{" "}
            {q.data.counts.pending_escalations}
          </p>
        )}
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>{label("Reference")}</th>
                <th>{label("Status")}</th>
                <th>{label("Submitted")}</th>
                <th>{label("Human review")}</th>
              </tr>
            </thead>
            <tbody>
              {q.data?.items.map((r) => (
                <tr key={r.id}>
                  <td>
                    <Link to={"/cases/" + r.id}>
                      {r.reference} <ArrowRight size={13} />
                    </Link>
                  </td>
                  <td>
                    <span className="badge">{label(pretty(r.status))}</span>
                  </td>
                  <td>{stamp(r.created_at, lang)}</td>
                  <td>{label(r.review ? "Required" : "Reviewed")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {q.isPending ? (
          <p>Loading cases…</p>
        ) : (
          q.data?.items.length === 0 && (
            <p className="empty">{label("No cases match this view.")}</p>
          )
        )}
        <Pager page={page} more={q.data?.items.length === 20} set={setPage} />
      </Panel>
    </>
  );
}
export function CasePage({ dep, manage, audit }: { dep: string; manage: boolean; audit?: boolean }) {
  const { id } = useParams(),
    base = "/casework/departments/" + dep,
    url = base + "/cases/" + encodeURIComponent(id ?? ""),
    validId = z.uuid().safeParse(id).success,
    [page, setPage] = useState(0),
    q = useRead(url + "?offset=" + page * 25, detail, validId),
    directories = useRead(base + "/options", options),
    lang = useContext(Language),
    label = useLabel();
  return (
    <>
      <Link to="/">
        <ArrowLeft size={15} /> Case queue
      </Link>
      <Notice error={q.error} />
      {!validId ? (
        <p role="alert">Invalid case reference.</p>
      ) : (
        q.isPending && "Loading case…"
      )}
      {q.data && (
        <>
          <h1>{q.data.reference}</h1>
          <span className="badge">{label(pretty(q.data.status))}</span>
          <Panel title={label("Case information")}>
            <dl>
              {[
                ["Submitted", stamp(q.data.created_at, lang)],
                [
                  "Category",
                  directories.data?.categories.find(
                    (c) => c.id === q.data?.category,
                  )?.name ??
                    q.data.category ??
                    "Awaiting classification",
                ],
                ["Department", q.data.department ?? "Awaiting routing"],
                [
                  "Assigned officer",
                  directories.data?.officers.find(
                    (o) => o.id === q.data?.assignee,
                  )?.name ??
                    q.data.assignee ??
                    "Unassigned",
                ],
                ["Human review", q.data.review ? "Required" : "Reviewed"],
                ["Locality", q.data.locality ?? "Withheld or unavailable"],
                ["Taluka", q.data.taluka ?? "Withheld or unavailable"],
              ].map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
            {q.data.citizen_service && <p>Citizen-selected service · <strong>{q.data.citizen_service}</strong></p>}
            <h3>{label("Original citizen statement")}</h3>
            <p>{q.data.statement ?? "Content withheld by privacy policy."}</p>
          </Panel>
          <AgentCockpit row={q.data} />
          <Intelligence
            key={id}
            gid={id!}
            dep={dep}
            proposals={q.data.pending_escalations}
          />
          <Decisions
            key={id + ":" + q.data.version}
            url={url}
            row={q.data}
            choices={directories.data}
            manage={manage}
          />
          <Panel title={label("Case history")}>
            {q.data.events.map((e, i) => (
              <p key={i}>
                <time>{stamp(e.at, lang)}</time> · {pretty(e.status)}
              </p>
            ))}
            {q.data.history.map((d) => (
              <p key={d.id}>
                {d.actor_type === "SYSTEM" ? "Automated decision" : "Human decision"} · {pretty(d.action)} ·{" "}
                {d.note ?? stamp(d.at, lang)}
              </p>
            ))}
            <Pager
              page={page}
              set={setPage}
              more={q.data.history.length === 25 || q.data.events.length === 25}
            />
          </Panel>
          {audit && import.meta.env.VITE_PHASE11_LAB === "true" && (
            <CaseTrace key={url} path={url} />
          )}
          {import.meta.env.VITE_PHASE10_LAB === "true" && (
            <Automation
              dep={dep}
              gid={id!}
              version={q.data.version}
              status={q.data.status}
              assigned={q.data.assignee === session.get()?.id}
              manage={manage}
            />
          )}
        </>
      )}
    </>
  );
}
function Decisions({
  url,
  row,
  choices,
  manage,
}: {
  url: string;
  row: z.infer<typeof detail>;
  choices?: z.infer<typeof options>;
  manage: boolean;
}) {
  const [action, setAction] = useState(""),
    [target, setTarget] = useState(""),
    [note, setNote] = useState(""),
    [confirmed, setConfirmed] = useState(false),
    a = useAction(),
    label = useLabel();
  const assignedToActor = row.assignee === session.get()?.id;
  const allowed = [
    ...(!row.department && row.status === "awaiting_human_review"
      ? ["route"]
      : []),
    ...(manage && ["routed", "in_progress", "reopened"].includes(row.status)
      ? ["assign", "transfer"]
      : []),
    ...(["routed", "reopened"].includes(row.status) && assignedToActor
      ? ["start"]
      : []),
    ...(row.status === "in_progress" && assignedToActor ? ["resolve"] : []),
  ];
  if (!allowed.length) return null;
  return (
    <Panel title={label("Record a human decision")}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void a.act(async () => {
            await api(url + "/decisions", record, {
              method: "POST",
              body: {
                action,
                confirmed,
                version: row.version,
                ...(["route", "transfer"].includes(action)
                  ? { category: target }
                  : action === "assign"
                    ? { officer: target }
                    : {}),
                ...(note.trim() ? { note: note.trim() } : {}),
              },
            });
          });
        }}
      >
        <label>
          {label("Decision")}
          <select
            required
            value={action}
            onChange={(e) => {
              setAction(e.target.value);
              setTarget("");
              setConfirmed(false);
            }}
          >
            <option value="">{label("Choose action")}</option>
            {allowed.map((x) => (
              <option key={x} value={x}>
                {label(
                  {
                    route: "Classify and route",
                    assign: "Assign officer",
                    start: "Start investigation",
                    resolve: "Submit resolution",
                    transfer: "Transfer to another department",
                  }[x] ?? x,
                )}
              </option>
            ))}
          </select>
        </label>
        {["route", "assign"].includes(action) && (
          <label>
            {label(action === "route" ? "Reviewed category" : "Target officer")}
            <select
              required
              value={target}
              onChange={(e) => {
                setTarget(e.target.value);
                setConfirmed(false);
              }}
            >
              <option value="">Select</option>
              {(action === "route"
                ? choices?.categories
                : choices?.officers
              )?.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name}
                </option>
              ))}
            </select>
          </label>
        )}
        {action === "transfer" && (
          <label>
            Destination department and category
            <select
              required
              value={target}
              onChange={(e) => {
                setTarget(e.target.value);
                setConfirmed(false);
              }}
            >
                <option value="">—</option>
                {choices?.transfers?.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
          </label>
        )}
        <label>
          {label(
            action === "resolve" ? "Resolution for citizen" : "Decision reason",
          )}
          <textarea
            maxLength={2000}
            required={["route", "resolve", "transfer"].includes(action)}
            value={note}
            onChange={(e) => {
              setNote(e.target.value);
              setConfirmed(false);
            }}
          />
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={confirmed}
            onChange={(e) => setConfirmed(e.target.checked)}
          />
          {label("I confirm this decision for version")} {row.version}.
        </label>
        <Notice error={a.error} />
        <Button
          variant="primary"
          disabled={!action || !confirmed || a.busy || a.uncertain}
        >
          {label("Record decision")}
        </Button>
        {import.meta.env.VITE_PHASE10_LAB === "true" &&
          ["route", "assign"].includes(action) && (
            <Button
              type="button"
              disabled={!target || a.busy || a.uncertain}
              onClick={() =>
                void a.act(async () => {
                  await api(
                    url.replace("/casework/", "/automation/") + "/proposals",
                    z.object({ id: z.uuid() }),
                    {
                      method: "POST",
                      body: {
                        kind: action,
                        version: row.version,
                        target_id: target,
                        request_id: crypto.randomUUID(),
                      },
                    },
                  );
                })
              }
            >
              Propose for human review
            </Button>
          )}
        {a.uncertain && <Link to="/">Reconcile in queue</Link>}
      </form>
    </Panel>
  );
}
