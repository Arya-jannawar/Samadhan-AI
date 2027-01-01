import { PolicyFacts } from "./livePolicy";
import { Button } from "./components/ui/button";
import { SupportingFile } from "./supportingFile";
import { Automation } from "./automation";
import { CaseTrace } from "./trace";
import { CaseTasks } from "./departmentTasks";
import { FieldVerification } from "./fieldVerification";
import { z } from "zod";
import { useContext, useEffect, useRef, useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  ClipboardList,
  Clock3,
  Files,
  FolderOpen,
  Search,
  ShieldCheck,
} from "lucide-react";
import { detail, options, policyGate, queue, record } from "./contracts";
import { Intelligence, slaView } from "./intelligence";
import { api, ApiError, session } from "./api";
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
      {row.live && <PolicyFacts rule={row.live}/>}
      {!row.live && row.policy && (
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
export function Queue({ dep, overview = false, allDepartments = false, view, reference = "" }: {
  dep: string; overview?: boolean; allDepartments?: boolean; view?: "assigned" | "reviews" | "escalations"; reference?: string;
}) {
  const [filters, setFilters] = useState<Record<string, string>>({
    reference,
    ...(view === "assigned" ? { assignment: "mine" } : {}),
    ...(view === "reviews" ? { review: "true" } : {}),
    ...(view === "escalations" ? { sla: "elevated_risk" } : {}),
  }),
    [page, setPage] = useState(0),
    lang = useContext(Language),
    t = useText(),
    label = useLabel();
  const base = "/casework/departments/" + dep,
    params = new URLSearchParams({
      ...Object.fromEntries(Object.entries(filters).filter(([, v]) => v)),
      limit: "20",
      offset: String(page * 20),
    }),
    q = useRead(
      allDepartments ? "/casework/grievances?" + params : base + "/queue?" + params,
      queue,
    ),
    directories = useRead(base + "/options", options, !allDepartments);
  const categoryOptions = q.data?.categories ?? directories.data?.categories ?? [];
  const field = (k: string, v: string) => {
    setFilters({ ...filters, [k]: v });
    setPage(0);
  };
  const counts = q.data?.counts;
  return (
    <>
      <div className="officer-heading">
        <div><h1>{view === "assigned" ? "Assigned to me" : view === "reviews" ? "Review queue" : view === "escalations" ? "Escalation watch"
          : t(overview ? "Grievance command center" : "All grievances", "प्रकरण सूची", "प्रकरण सूची")}</h1>
        <p>{view === "escalations" ? "Find elevated risks and breaches, then inspect escalation proposals on the case." : allDepartments ? "All grievances across departments authorized for your account." : "Prioritize, review and resolve cases in your department."}</p></div>
        <Link className="officer-heading-link" to="/analytics">Department analytics <ArrowRight size={15}/></Link>
      </div>
      <div className={overview ? "metrics metrics-overview" : "metrics"}>
        {(
          [
            ...(overview || allDepartments ? [[Files, "Visible grievances", "total"] as const] : []),
            [ClipboardList, "Review required", "awaiting_human_review"],
            [FolderOpen, "In progress", "in_progress"],
            ...(!overview ? [[Clock3, "Approaching deadline", "approaching_deadline"] as const] : []),
            [ShieldCheck, "Resolved", "resolved"],
          ] as const
        ).map(([Icon, title, k]) => (
          <div key={k}>
            <Icon />
            <span>{label(title)}</span>
            <strong>{counts ? (k === "total"
              ? (q.data?.total ?? ["registered", ...states].reduce((total, state) => total + (counts[state] ?? 0), 0))
              : counts[k] ?? 0) : "—"}</strong>
          </div>
        ))}
        {allDepartments && q.data?.initial_review_count != null && (
          <div>
            <ClipboardList />
            <span>{label("Initial Review (unrouted)")}</span>
            <strong>{q.data.initial_review_count}</strong>
          </div>
        )}
      </div>
      <div className={overview ? "queue-layout" : undefined}>
      <Panel
        title={allDepartments ? t("Authorized grievances", "अधिकृत प्रकरण", "अधिकृत प्रकरणे") : t("Department cases", "विभागीय प्रकरण", "विभागाची प्रकरणे")}
      >
        <div className="filters">
          <label>
            <span>
              <Search size={15} />
              {label("Tracking reference")}
            </span>
            <input
              maxLength={64}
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
            <select value={filters.category ?? ""} onChange={(e) => field("category", e.target.value)}>
              <option value="">{label("All")}</option>
              {categoryOptions.map((c) => (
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
              value={filters.submitted ?? ""}
              onChange={(e) => field("submitted", e.target.value)}
            />
          </label>
        </div>
        <Notice error={q.error} />
        {q.data && (
          <p className="totals">
              My assignments {q.data.counts.mine ?? 0} · Unassigned{" "}
            {q.data.counts.unassigned ?? 0} · Breaches{" "}
            {q.data.counts.actual_breach ?? 0} · Pending pairs{" "}
            {q.data.counts.pending_pairs ?? 0} · Pending escalations{" "}
            {q.data.counts.pending_escalations ?? 0}
          </p>
        )}
        {Object.values(filters).some(Boolean) && (
          <Button type="button" variant="ghost" onClick={() => {setFilters({}); setPage(0);}}>Clear filters</Button>
        )}
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>{label("Reference")}</th>
                {allDepartments && <th>{label("Department")}</th>}
                <th>{label("Status")}</th>
                <th>{label("Priority")}</th>
                <th>{label("Submitted")}</th>
                <th>{label("Human review")}</th>
                <th>{label("Escalation")}</th>
              </tr>
            </thead>
            <tbody>
              {q.data?.items.map((r) => (
                <tr key={r.id}>
                  <td>
                    <Link className="record-id" to={"/cases/" + r.id + (allDepartments && r.department ? "?dep=" + r.department : view === "escalations" ? "?view=sla" : "")}>
                      {r.reference} <ArrowRight size={13} />
                    </Link>
                  </td>
                  {allDepartments && <td>{r.department_name ?? "—"}</td>}
                  <td>
                    <span className="product-status" data-state={r.status}>{label(pretty(r.status))}</span>
                  </td>
                  <td>{r.priority ?? "MEDIUM"}</td>
                  <td>{stamp(r.created_at, lang)}</td>
                  <td>{label(r.review ? "Required" : "Reviewed")}</td>
                  <td>{r.escalation_status ? pretty(r.escalation_status) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {q.isPending ? (
          <p role="status">Loading cases…</p>
        ) : q.error ? (
          <p className="empty" role="status">
            {((q.error as { status?: number })?.status === 403 ||
              (q.error as { status?: number })?.status === 404)
              ? label("Access denied for this department or scope.")
              : label("Department queue API is currently unavailable. Please retry.")}
          </p>
        ) : (
          q.data?.items.length === 0 && (
            <p className="empty">
              {view === "reviews"
                ? label("No cases are awaiting intake review in this department.")
                : filters.assignment === "unassigned"
                  ? label("No unassigned cases in this department.")
                  : label("No cases in this department yet. Confirmed grievances awaiting initial routing appear under Initial review for administrators.")}
            </p>
          )
        )}
        <Pager page={page} more={q.data?.items.length === 20} set={setPage} />
      </Panel>
      {overview && <aside className="queue-alerts">
        <Panel title={t("Alert overview", "चेतावनियाँ", "सूचना")}>
          <p>{t("Select an alert to filter the current results.", "परिणाम छाँटने के लिए चेतावनी चुनें।", "निकाल गाळण्यासाठी सूचना निवडा.")}</p>
          {([
            [AlertTriangle, "Recorded breaches", "sla", "actual_breach"],
            [Clock3, "Approaching deadline", "sla", "approaching_deadline"],
            [ClipboardList, "Review required", "status", "awaiting_human_review"],
          ] as const).map(([Icon, title, key, value]) => (
            <Button key={value} variant="outline" aria-pressed={filters[key] === value}
              onClick={() => field(key, filters[key] === value ? "" : value)}>
              <Icon size={18} />
              {label(title)}
              <strong>{counts ? counts[value] ?? 0 : "—"}</strong>
            </Button>
          ))}
          <Link to="/officer/sla">{label("SLA monitor")} <ArrowRight size={15} /></Link>
        </Panel>
      </aside>}
      </div>
    </>
  );
}
export function CasePage({ dep, departmentName, manage, audit, onSwitchDepartment }: { dep: string; departmentName: string; manage: boolean; audit?: boolean; onSwitchDepartment?: (depId: string) => void }) {
  const { id } = useParams(),
    [params] = useSearchParams(),
    base = "/casework/departments/" + dep,
    url = base + "/cases/" + encodeURIComponent(id ?? ""),
    validId = z.uuid().safeParse(id).success,
    [page, setPage] = useState(0),
    q = useRead(url + "?offset=" + page * 25, detail, validId),
    directories = useRead(base + "/options", options),
    lang = useContext(Language),
    label = useLabel();
  const { hash } = useLocation();
  useEffect(() => {
    const err = q.error as (Error & { status?: number }) | null;
    if (!(err?.status === 404 && validId && onSwitchDepartment)) return;
    let cancelled = false;
    void api(
      "/grievances/" + encodeURIComponent(id ?? "") + "/sla",
      z.object({ policy: z.object({ department_id: z.string() }).nullable().optional() }),
    )
      .then((res) => {
        const actualDep = res.policy?.department_id;
        if (!cancelled && actualDep && actualDep !== dep) onSwitchDepartment(actualDep);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [q.error, validId, id, dep, onSwitchDepartment]);
  useEffect(() => {
    if (q.data && hash === "#case-work-orders") document.getElementById("case-work-orders")?.scrollIntoView();
  }, [q.data, hash]);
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
          <div className="officer-heading"><div><p className="product-kicker">Case record</p><h1 className="case-reference">{q.data.reference}</h1></div>
          <span className="product-status" data-state={q.data.status}>{label(pretty(q.data.status))}</span></div>
          <div className="case-columns">
          <div className="case-column">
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
                ["Department", q.data.department === dep ? departmentName : q.data.department ?? "Awaiting routing"],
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
            {Object.entries(q.data.answers ?? {}).map(([field,value])=>
              <p key={field}><strong>{pretty(field)}</strong> · {String(value)}</p>)}
          </Panel>
          {import.meta.env.VITE_PHASE10_LAB === "true" && id && (
            <SupportingFile key={"support:" + id + ":" + q.data.version} caseId={id} />
          )}
          {import.meta.env.VITE_PHASE10_LAB === "true" && q.data.department === dep &&
            (q.data.live?.evidence==="before_after" || (q.data.statement &&
            q.data.policy?.sensitive === false && q.data.policy.identity_hiding === false)) && (
            <FieldVerification senior={audit} key={"field:" + id + ":" + q.data.version} gid={id!} dep={dep} version={q.data.version}
              statement={q.data.statement ?? "Protected complaint · verify privately"} locality={q.data.locality} />
          )}
          <Panel title={label("Case history")}>
            {q.data.events.map((e, i) => <p key={`${e.status}-${e.at}-${i}`}><time>{stamp(e.at, lang)}</time> · {pretty(e.status)}</p>)}
            {q.data.history.map((d) => <p key={`${d.id}-${d.action}`}>{d.actor_type === "SYSTEM" ? "Automated decision" : "Human decision"} · {pretty(d.action)} · {d.note ?? stamp(d.at, lang)}</p>)}
            <Pager page={page} set={setPage} more={q.data.history.length === 25 || q.data.events.length === 25} />
          </Panel>
          </div>
          <div className="case-column">
          <AgentCockpit row={q.data} />
          <Intelligence
            key={id + ":" + params.get("view")}
            gid={id!}
            dep={dep}
            proposals={q.data.pending_escalations}
            defaultTab={params.get("view") === "incidents" ? "Duplicate review" : params.get("view") === "sla" ? "SLA and escalation" : undefined}
          />
          {audit && import.meta.env.VITE_PHASE11_LAB === "true" && (
            <CaseTrace key={url} path={url} />
          )}
          </div>
          <div className="case-column">
          {import.meta.env.VITE_PHASE10_LAB === "true" && (
            <div id="department-tasks">
              <CaseTasks key={"tasks:" + id} dep={dep} gid={id!} manage={manage} priority={q.data.priority} statement={q.data.statement} />
            </div>
          )}
          <Decisions
            key={"decisions:" + id}
            url={url}
            row={q.data}
            choices={directories.data}
            manage={manage}
          />
          <Panel title="Priority, deadline & reassignment">
            <dl className="case-meta">
              <dt>Priority</dt><dd>{q.data.priority ?? "MEDIUM"}</dd>
              <dt>Review deadline</dt><dd>{q.data.review_deadline ? stamp(q.data.review_deadline, lang) : "—"}</dd>
              <dt>Escalation status</dt><dd>{q.data.escalation_status ? pretty(q.data.escalation_status) : "None"}</dd>
              <dt>Reassignments</dt><dd>{q.data.reassignment_history?.length ?? 0}</dd>
            </dl>
          </Panel>
          {(import.meta.env.VITE_AUTOMATION_LAB === "true" ||
            (import.meta.env.MODE === "test" && import.meta.env.VITE_PHASE10_LAB === "true")) && (
            <div id="case-work-orders">
            <Automation
              dep={dep}
              gid={id!}
              version={q.data.version}
              status={q.data.status}
              assigned={q.data.assignee === session.get()?.id}
              manage={manage}
            />
            </div>
          )}
          </div>
          </div>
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
    [decisionSaved, setDecisionSaved] = useState(""),
    [versionRefreshed, setVersionRefreshed] = useState(false),
    prevVersion = useRef(row.version),
    justSavedRef = useRef(false),
    a = useAction(),
    label = useLabel();
  useEffect(() => {
    if (prevVersion.current !== row.version) {
      prevVersion.current = row.version;
      if (justSavedRef.current) {
        justSavedRef.current = false;
        setAction("");
        setTarget("");
        setNote("");
        setConfirmed(false);
        setVersionRefreshed(false);
      } else {
        setConfirmed(false);
        setVersionRefreshed(true);
      }
    }
  }, [row.version]);
  const transferOptions = choices?.transfers ?? [];
  const noTransfersAvailable = action === "transfer" && Boolean(choices) && transferOptions.length === 0;
  const assignedToActor = row.assignee === session.get()?.id;
  const isUrgentPriority = ["HIGH", "CRITICAL"].includes((row.priority ?? "").toUpperCase());
  const recommendedOfficer =
    choices?.officers.find((o) =>
      isUrgentPriority ? o.priority_tier === "high" : o.priority_tier === "low",
    ) ?? choices?.officers[0];
  const allowed = [
    ...(!row.department && row.status === "awaiting_human_review"
      ? ["route"]
      : []),
    ...(manage && ["routed", "in_progress", "reopened"].includes(row.status)
      ? ["assign", "transfer"]
      : []),
    ...(["routed", "reopened"].includes(row.status) && (assignedToActor || !row.assignee)
      ? ["start"]
      : []),
    ...(row.status === "in_progress" && assignedToActor ? ["resolve"] : []),
  ];
  if (!allowed.length) {
    if (row.status === "resolved" || row.status === "closed") {
      return decisionSaved ? (
        <Panel title={label("Record a human decision")}>
          <p className="notice" role="status">{decisionSaved}</p>
        </Panel>
      ) : null;
    }
    const reason =
      !row.department && row.status === "awaiting_human_review"
        ? "This case is awaiting administrator Initial Review before department routing."
        : !row.assignee && !manage
          ? "This case is unassigned. An administrator or department supervisor must assign it to an officer before work can start or be resolved."
          : row.assignee && !assignedToActor && !manage
            ? "This case is assigned to another officer. Only the assigned officer can start or resolve it."
            : "No review actions are available for your current role on this case state.";
    return (
      <Panel title={label("Record a human decision")}>
        <p className="muted" role="status">
          {reason}
        </p>
      </Panel>
    );
  }
  return (
    <Panel title={label("Record a human decision")}>
      <form
        aria-label={label("Record a human decision")}
        onSubmit={(e) => {
          e.preventDefault();
          setDecisionSaved("");
          setVersionRefreshed(false);
          const submittedAction = action;
          void a.act(async () => {
            justSavedRef.current = true;
            try {
              await api(url + "/decisions", record, {
                method: "POST",
                body: {
                  action: submittedAction,
                  confirmed,
                  version: row.version,
                  ...(["route", "transfer"].includes(submittedAction)
                    ? { category: target }
                    : submittedAction === "assign"
                      ? { officer: target }
                      : {}),
                  ...(note.trim() ? { note: note.trim() } : {}),
                },
              });
              setDecisionSaved(
                submittedAction === "resolve"
                  ? "Resolution recorded. Case status is now Resolved; citizen acceptance is pending before the case closes."
                  : "Decision recorded.",
              );
            } catch (err) {
              justSavedRef.current = false;
              throw err;
            }
          });
        }}
      >
        <label>
          {label("Decision")}
          <select
            required
            value={action}
            onChange={(e) => {
              const nextAction = e.target.value;
              setAction(nextAction);
              setTarget(
                nextAction === "assign" && recommendedOfficer
                  ? recommendedOfficer.id
                  : "",
              );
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
          <>
          {action === "assign" && recommendedOfficer && (
            <p className="muted" role="status">
              Priority: <strong>{row.priority ?? "MEDIUM"}</strong> — Recommended:{" "}
              <strong>{recommendedOfficer.name}</strong> (
              {isUrgentPriority
                ? "high/urgent cases go to Supervisor"
                : "low/non-urgent cases go to Duty Officer or Admin"}
              ).
            </p>
          )}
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
                  {"role_label" in v && v.role_label
                    ? `${v.name} (${v.role_label})`
                    : v.name}
                </option>
              ))}
            </select>
          </label>
          </>
        )}
        {action === "transfer" && (
          <>
          <label>
            Destination department and category
            <select
              required
              disabled={noTransfersAvailable}
              value={target}
              onChange={(e) => {
                setTarget(e.target.value);
                setConfirmed(false);
              }}
            >
                <option value="">
                  {noTransfersAvailable ? "No authorized destination departments" : "Select destination"}
                </option>
                {transferOptions.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
          </label>
          {noTransfersAvailable && (
            <p className="muted" role="status">
              No authorized destination departments are available for transfer. A department supervisor or administrator with destination-department assignment access is required.
            </p>
          )}
          </>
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
        {a.error instanceof ApiError && a.error.code === "department_tasks_incomplete" && (
          <p className="muted">
            <a href="#department-tasks">Go to Department tasks</a> to start and complete the open task.
          </p>
        )}
        {versionRefreshed && (
          <p className="muted" role="status">
            Updated to version {row.version}. Your note is preserved — review the latest record and re-confirm before recording.
          </p>
        )}
        {decisionSaved && <p className="notice" role="status">{decisionSaved}</p>}
        <Button
          variant="primary"
          disabled={!action || !confirmed || noTransfersAvailable || a.busy || a.uncertain}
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
