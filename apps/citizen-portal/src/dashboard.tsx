import { DashboardChannelsCard, useCapabilities } from "./MultichannelHub";
import { PilotSpeech } from "./pilotSpeech";
import { Resolutions } from "./resolutions";
import { useState, useSyncExternalStore } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { FilePenLine, Search, ArrowRight, FolderOpen, Inbox, CheckCircle2, Clock3, FileText, Mic, MessageCircle, Copy, LogOut, Loader2, Bot } from "lucide-react";
import { api, session } from "./api";
import { draft, grievance, event } from "./contracts";
import { useLang } from "./i18n";
import { Button } from "./components/ui/button";
import { SupportingFile } from "./supportingFile";
import { BeforePhotoControl, citizenBeforePhotoSchema, uploadBeforePhoto } from "./BeforePhotoControl";
import { z } from "zod";
import { Field, Frame, Notice, Panel, submit, useAction } from "./common";
import { Notifications } from "./notifications";

const size = 10;

function Pager({
  page,
  set,
  more,
}: {
  page: number;
  set: (p: number) => void;
  more: boolean;
}) {
  const { t } = useLang();
  return (
    <div className="mt-4 flex items-center justify-end gap-2 border-t border-gov-border pt-3">
      <Button variant="quiet" disabled={!page} onClick={() => set(page - 1)}>
        {t("prev")}
      </Button>
      <span className="min-w-[2rem] text-center text-sm font-semibold text-gov-muted">
        {page + 1}
      </span>
      <Button
        variant="quiet"
        disabled={!more || page >= 999}
        onClick={() => set(page + 1)}
      >
        {t("next")}
      </Button>
    </div>
  );
}

function Listing({ drafts, manage = false }: { drafts: boolean; manage?: boolean }) {
  const { t, label, date, tr } = useLang(),
    [page, set] = useState(0),
    [search, setSearch] = useState(""),
    [status, setStatus] = useState(""),
    [submitted, setSubmitted] = useState(""),
    [table, setTable] = useState(false);
  const endpoint = drafts ? "/grievance-drafts" : "/grievances";
  const q = useQuery({
    queryKey: [endpoint, page],
    queryFn: ({ signal }) =>
      drafts
        ? api(endpoint + "?limit=10&offset=" + page * size, draft.array(), {
            signal,
          }).then((rows) =>
            rows.map((x) => ({
              id: x.id,
              title: x.complaint_text,
              body: x.complaint_text,
              state: x.state,
              date: x.updated_at,
            })),
          )
        : api(endpoint + "?limit=10&offset=" + page * size, grievance.array(), {
            signal,
          }).then((rows) =>
            rows.map((x) => ({
              id: x.id,
              title: x.reference,
              body: x.complaint_text ?? "",
              state: x.status,
              date: x.created_at,
            })),
          ),
  });
  const Icon = drafts ? FolderOpen : Inbox;
  const results = (q.data ?? []).filter((x) =>
    (!status || x.state === status) && (!submitted || x.date?.slice(0, 10) === submitted)
    && (x.title + " " + x.body).toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()));
  return (
    <Panel title={t(drafts ? "drafts" : "cases")}>
      {manage && !drafts && (
        <div className="record-filters">
          <Field label={tr("Search this page", "इस पृष्ठ में खोजें", "या पानावर शोधा")}><input value={search} onChange={(e) => setSearch(e.target.value)} /></Field>
          <Field label={t("status")}><select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">{tr("All statuses", "सभी स्थितियाँ", "सर्व स्थिती")}</option>
            {["registered","awaiting_human_review","routed","in_progress","resolved","closed","reopened"].map(value => <option key={value} value={value}>{label(value)}</option>)}
          </select></Field>
          <Field label={tr("Submission date (UTC)", "जमा करने की तारीख (UTC)", "नोंदणी तारीख (UTC)")}><input type="date" value={submitted} onChange={(e) => setSubmitted(e.target.value)}/></Field>
          <Button type="button" variant="secondary" aria-pressed={table} onClick={() => setTable(!table)}>{table ? tr("List view", "सूची दृश्य", "यादी दृश्य") : tr("Table view", "तालिका दृश्य", "तक्ता दृश्य")}</Button>
        </div>
      )}
      {q.isPending && (
        <p role="status" className="text-sm text-gov-muted">
          {t("loading")}
        </p>
      )}
      <Notice error={q.error} />
      {q.isError && <Button onClick={() => q.refetch()}>{t("retry")}</Button>}
      {q.isSuccess && results.length === 0 && (
        <p className="flex flex-col items-center gap-3 py-10 text-center text-sm text-gov-muted">
          <span className="rounded-full bg-gov-sky p-4 text-gov-blue">
            <Icon size={26} />
          </span>
          {t("empty")}
        </p>
      )}
      {table && results.length ? (
        <div className="citizen-table-scroll"><table className="citizen-table"><thead><tr>
          <th>{t("reference")}</th><th>{t("status")}</th><th>{tr("Submitted", "जमा किया", "नोंदणी")}</th>
        </tr></thead><tbody>{results.map((x) => <tr key={x.id}>
          <td><Link className="record-id text-gov-blue" to={"/track/" + x.id}>{x.title}</Link></td>
          <td><span className="product-status" data-state={x.state}>{label(x.state)}</span></td><td>{date(x.date)}</td>
        </tr>)}</tbody></table></div>
      ) : <ul className="divide-y divide-gov-border">
        {results.map((x) => (
          <li key={x.id}>
            <Link
              className="group flex items-center gap-3 py-3.5 transition-colors hover:bg-slate-50 -mx-2 px-2 rounded-md"
              to={(drafts ? "/draft/" : "/track/") + x.id}
            >
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-gov-sky text-gov-blue">
                <Icon size={18} />
              </span>
              <span className="min-w-0 flex-1">
                <strong className="block truncate font-semibold text-gov-navy group-hover:text-gov-blue">
                  {drafts ? x.title : x.body || x.title}
                </strong>
                <small className="text-xs text-gov-muted">{!drafts && <span className="record-id">{x.title} · </span>}{date(x.date)}</small>
              </span>
              <span className="product-status max-w-[45%] shrink-0" data-state={x.state}>{label(x.state)}</span>
              <ArrowRight
                size={16}
                className="shrink-0 text-slate-400 group-hover:text-gov-blue"
              />
            </Link>
          </li>
        ))}
      </ul>}
      {(page > 0 || q.data?.length === size) && (
        <Pager page={page} set={set} more={q.data?.length === size} />
      )}
    </Panel>
  );
}

export function Dashboard() {
  const { t, tr } = useLang(),
    me = useSyncExternalStore(session.subscribe, session.get);
  const latest = useQuery({
    queryKey: ["citizen-overview"],
    queryFn: ({ signal }) => api("/grievances?limit=100&offset=0", grievance.array(), { signal }),
  });
  const lab = import.meta.env.VITE_PHASE10_LAB === "true";
  const metrics = [
    [FileText, tr("Grievances", "शिकायतें", "तक्रारी"), latest.data?.length],
    [Clock3, tr("Active", "सक्रिय", "सक्रिय"), latest.data?.filter(x => ["registered", "routed", "in_progress", "reopened", "awaiting_human_review"].includes(x.status)).length],
    [CheckCircle2, tr("Resolved", "समाधान हुआ", "सोडवलेल्या"), latest.data?.filter(x => ["resolved","closed"].includes(x.status)).length],
    [Inbox, tr("Awaiting review", "समीक्षा की प्रतीक्षा", "पडताळणीच्या प्रतीक्षेत"), latest.data?.filter(x => x.status === "awaiting_human_review").length],
  ] as const;
  return (
    <section className="gov-container space-y-6 py-8 pb-16">
      <div className="citizen-banner">
        <div>
          <p className="gov-eyebrow mb-2">{t("dashboard")}</p>
          <h1 className="product-title wrap-anywhere">{tr("Welcome", "स्वागत है", "स्वागत आहे")}{me?.display_name ? ", " + me.display_name : ""}</h1>
          <p className="mt-2 text-sm text-gov-muted">{tr("Report issues, track progress and stay informed.", "समस्याएँ दर्ज करें, प्रगति देखें और जानकारी पाएँ।", "समस्या नोंदवा, प्रगती पाहा आणि माहिती मिळवा.")}</p>
        </div>
        <Button asChild className="shrink-0">
          <Link to="/intake">
            <FilePenLine size={17} />
            {t("submit")}
          </Link>
        </Button>
      </div>
      <Notice error={latest.error} />
      <div className="metric-cards">{metrics.map(([Icon, title, value]) =>
        <div className="metric-card" key={title}><Icon aria-hidden="true" /><strong>{value ?? "—"}</strong><span>{title}</span></div>)}
      </div>
      {latest.data?.length === 100 && <p className="product-muted text-xs">{tr("Figures cover the latest 100 grievances.", "आँकड़े पिछली 100 शिकायतों के हैं।", "आकडे शेवटच्या 100 तक्रारींचे आहेत.")}</p>}
      <div className="dashboard-shortcuts">
        <Link to="/track"><Search />{t("track")}<ArrowRight /></Link>
        {lab && <Link to="/citizen/voice"><Mic />{tr("Voice assistant", "वॉइस सहायक", "आवाज सहाय्यक")}<ArrowRight /></Link>}
        {lab && <Link to="/whatsapp-sandbox"><MessageCircle />WhatsApp sandbox<ArrowRight /></Link>}
        <Link to="/citizen/grievances"><FileText />{t("cases")}<ArrowRight /></Link>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Listing drafts={false} />
        <Listing drafts />
      </div>
      <DashboardChannelsCard />
      {import.meta.env.VITE_NATIVE_FIXTURE_PILOT === "true" && <PilotSpeech />}
    </section>
  );
}

export function MyGrievances() {
  const { t } = useLang();
  return <Frame title={t("cases")}><Listing drafts={false} manage /><Listing drafts /></Frame>;
}

export function SettingsPage() {
  const { tr, t } = useLang();
  const me = useSyncExternalStore(session.subscribe, session.get);
  return <Frame title={tr("Settings", "सेटिंग्स", "सेटिंग्ज")}>
    <Panel title={tr("Your profile", "आपकी प्रोफ़ाइल", "तुमचे प्रोफाइल")}>
      <dl className="tracking-facts"><dt>{t("name")}</dt><dd>{me?.display_name}</dd><dt>{t("email")}</dt><dd>{me?.email}</dd></dl>
      <Button type="button" variant="secondary" onClick={() => session.logout()}><LogOut size={15} />{t("logout")}</Button>
    </Panel>
  </Frame>;
}

export function UpdatesPage() {
  const { tr, t } = useLang();
  const [selected, setSelected] = useState("");
  const records = useQuery({
    queryKey: ["citizen-overview"],
    queryFn: ({ signal }) => api("/grievances?limit=100&offset=0", grievance.array(), { signal }),
  });
  const id = records.data?.find(row => row.id === selected)?.id ?? records.data?.[0]?.id;
  return <Frame title={tr("Notifications", "सूचनाएँ", "सूचना")}>
    <Panel title={tr("Grievance updates", "शिकायत की सूचनाएँ", "तक्रारीतील बदल")}>
      <Notice error={records.error} />
      {records.isPending && <p role="status">{t("loading")}</p>}
      {records.data && !id && <p>{t("empty")}</p>}
      {id && <><Field label={t("reference")}><select value={id} onChange={(e) => setSelected(e.target.value)}>
        {records.data?.map(row => <option value={row.id} key={row.id}>{row.reference}</option>)}
      </select></Field>
      {import.meta.env.VITE_PHASE10_LAB === "true" && <Notifications key={id} id={id} />}
      <Button asChild variant="secondary"><Link to={"/track/" + id}>{t("track")}<ArrowRight size={16}/></Link></Button></>}
    </Panel>
  </Frame>;
}

export function Lookup() {
  const { t } = useLang(),
    nav = useNavigate(),
    [ref, set] = useState(""),
    a = useAction();
  return (
    <Frame title={t("track")}>
      <Panel title={t("reference")}>
        <form
          onSubmit={(e) =>
            submit(e, () =>
              a.act(async () => {
                const row = await api(
                  "/grievances/by-reference/" + encodeURIComponent(ref.trim()),
                  grievance,
                );
                nav("/track/" + row.id);
              }),
            )
          }
        >
          <Field label={t("reference")}>
            <input
              required
              maxLength={100}
              value={ref}
              onChange={(e) => set(e.target.value)}
              placeholder="SAM-…"
            />
          </Field>
          <Button disabled={a.pending}>
            <Search size={16} />
            {t("lookup")}
          </Button>
          <Notice error={a.error} />
        </form>
      </Panel>
    </Frame>
  );
}

const AGENT_STEP_COPY: Record<string, [string, string, string]> = {
  awaiting_human_review: [
    "Awaiting authorized review.",
    "अधिकृत समीक्षा की प्रतीक्षा है।",
    "अधिकृत पडताळणीची प्रतीक्षा आहे.",
  ],
  routed: [
    "Sent to the responsible department.",
    "संबंधित विभाग को भेजा गया।",
    "संबंधित विभागाकडे पाठवले.",
  ],
  in_progress: [
    "Investigation opened. Awaiting the officer’s findings.",
    "जाँच शुरू हुई। अधिकारी की रिपोर्ट की प्रतीक्षा है।",
    "तपास सुरू झाला. अधिकाऱ्यांच्या अहवालाची प्रतीक्षा आहे.",
  ],
};

export function Tracking() {
  const { id } = useParams(),
    { t, label, date, tr, locale } = useLang(),
    loc = useLocation(),
    caps = useCapabilities(),
    [page, set] = useState(0),
    [copied, setCopied] = useState(false),
    autopilot =
      import.meta.env.VITE_AGENT_AUTOPILOT === "true" ||
      Boolean((loc.state as { pipeline?: boolean } | null)?.pipeline),
    url = "/grievances/" + encodeURIComponent(id ?? "");
  const q = useQuery({
      queryKey: ["grievance", id],
      queryFn: ({ signal }) => api(url, grievance, { signal }),
      refetchInterval: (query) => {
        const status = query.state.data?.status;
        if (!autopilot || !status) return false;
        return ["awaiting_human_review", "routed", "in_progress", "resolved"].includes(
          status,
        )
          ? 1600
          : false;
      },
    }),
    h = useQuery({
      queryKey: ["history", id, page],
      enabled: q.isSuccess,
      queryFn: ({ signal }) =>
        api(url + "/history?limit=10&offset=" + page * size, event.array(), {
          signal,
        }),
      refetchInterval: autopilot ? 1600 : false,
    }),
    beforeStatus = useQuery({
      queryKey: ["case-before-photo", id],
      enabled: q.isSuccess && Boolean(id),
      queryFn: ({ signal }) =>
        api(
          "/supporting-files/cases/" + encodeURIComponent(id ?? "") + "/before-photo",
          z.object({
            evidence: citizenBeforePhotoSchema.nullable(),
            before_requested: z.boolean(),
          }),
          { signal },
        ),
    });
  const progress = [
    ["registered", tr("Submitted", "जमा किया", "नोंदवली")],
    ["awaiting_human_review", tr("Under review", "समीक्षा में", "पडताळणीत")],
    ["routed", tr("Routed", "विभाग को भेजा", "विभागाकडे पाठवली")],
    ["in_progress", tr("In progress", "प्रगति में", "काम सुरू")],
    ["resolved", tr("Resolved", "समाधान हुआ", "सोडवली")],
  ] as const;
  const current =
    q.data?.status === "closed" ? "resolved" : q.data?.status;
  const recorded = new Set(h.data?.map((change) => change.new_status));
  const agentComplete =
    q.data?.status === "closed" || q.data?.status === "resolved";
  const agentLang = locale === "hi" ? 1 : locale === "mr" ? 2 : 0;
  const agentStatus =
    q.data?.status === "closed"
      ? "closed"
      : (q.data?.status ?? "awaiting_human_review");
  const agentLine = AGENT_STEP_COPY[agentStatus]?.[agentLang];
  return (
    <Frame title={t("track")}>
      <Notice error={q.error} />
      {q.isPending && <p className="text-gov-muted">{t("loading")}</p>}
      {q.data && (
        <>
          <Panel title={q.data.reference}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="product-status" data-state={q.data.status}>{label(q.data.status)}</span>
              <Button type="button" variant="secondary" onClick={async () => {
                try { await navigator.clipboard.writeText(q.data.reference); setCopied(true); }
                catch { setCopied(false); }
              }}><Copy size={15} />{copied ? tr("Copied", "कॉपी किया", "प्रत तयार झाली") : tr("Copy tracking ID", "ट्रैकिंग आईडी कॉपी करें", "मागोवा क्रमांक कॉपी करा")}</Button>
            </div>
            <p className="text-sm text-gov-muted">{date(q.data.created_at)}</p>
            <p className="mt-3 rounded-md border border-gov-border bg-slate-50 p-4 text-sm leading-relaxed whitespace-pre-wrap">
              {q.data.complaint_text}
            </p>
          </Panel>
          <Panel title={tr("Resolution progress", "समाधान की प्रगति", "निराकरणाची प्रगती")}>
            {autopilot && agentLine && !agentComplete && (
              <p className="agent-pipeline-banner" role="status">
                <Bot size={18} aria-hidden="true" />
                <Loader2 className="agent-spin" size={18} aria-hidden="true" />
                {agentLine}
              </p>
            )}
            <ol className="case-progress">{progress.map(([state, title]) => {
              const reached =
                current === state || recorded.has(state) || state === "registered";
              const working = autopilot && current === state && !agentComplete;
              return (
              <li
                key={state}
                aria-current={current === state ? "step" : undefined}
                className={[reached ? "reached" : "", working ? "working" : ""].filter(Boolean).join(" ")}
              >
                <span aria-hidden="true">
                  {reached ? <CheckCircle2 /> : working ? <Loader2 className="agent-spin" /> : <span />}
                </span>
                <span>{title}</span>
              </li>
              );
            })}</ol>
            {current === "reopened" && <p className="product-muted text-xs">{tr("This grievance has been reopened.", "यह शिकायत फिर से खोली गई है।", "ही तक्रार पुन्हा उघडली आहे.")}</p>}
          </Panel>
          {import.meta.env.VITE_PHASE10_LAB === "true" && id && (
            <SupportingFile path={"/supporting-files/cases/" + encodeURIComponent(id)} />
          )}
          {id && beforeStatus.data?.evidence && (
            <Panel title={tr("Before photo", "पहले की फ़ोटो", "आधीचा फोटो")}>
              <p className="text-sm text-gov-navy">
                {tr("Before photo attached", "पहले की फ़ोटो संलग्न है", "आधीचा फोटो जोडलेला आहे")} ·{" "}
                {beforeStatus.data.evidence.location_status === "reused" ||
                beforeStatus.data.evidence.location_status === "consented"
                  ? tr("Approximate location attached", "अनुमानित स्थान संलग्न", "अंदाजे ठिकाण जोडले")
                  : tr("Location not verified", "स्थान सत्यापित नहीं", "ठिकाण पडताळलेले नाही")}
                {beforeStatus.data.evidence.coarse_locality
                  ? ` · ${beforeStatus.data.evidence.coarse_locality}`
                  : ""}
              </p>
            </Panel>
          )}
          {id && beforeStatus.data?.before_requested && !beforeStatus.data.evidence && (
            <Panel title={tr("Before photo requested by reviewer", "समीक्षक द्वारा पहले की फ़ोटो मांगी गई", "तपासणीस यांनी आधीचा फोटो मागवला आहे")}>
              <BeforePhotoControl
                onUpload={async (photo) => {
                  await uploadBeforePhoto(
                    "/supporting-files/cases/" + encodeURIComponent(id) + "/before-photo",
                    photo,
                  );
                  await beforeStatus.refetch();
                }}
              />
            </Panel>
          )}
          <Panel title={t("timeline")}>
            <Notice error={h.error} />
            {h.isPending && t("loading")}
            {h.data?.length === 0 && t("empty")}
            <ol aria-label={t("timeline")} className="relative ml-3 space-y-4 border-l-2 border-gov-blue/30 pl-6">
              {h.data?.map((x, i) => (
                <li key={i} className="relative">
                  <span className="absolute -left-[1.6rem] top-1 h-3 w-3 rounded-full border-2 border-white bg-gov-blue shadow-sm" />
                  <strong className="block text-gov-navy">{label(x.new_status)}</strong>
                  <time className="text-xs text-gov-muted">{date(x.created_at)}</time>
                </li>
              ))}
            </ol>
            <Pager page={page} set={set} more={h.data?.length === size} />
          </Panel>
          <Panel title={t("feedback")}>
            {(import.meta.env.VITE_CASEWORK_ENABLED === "true" || caps.data?.casework.available) && id ? (
              <Resolutions id={id} />
            ) : (
              <p className="text-sm text-gov-muted">{t("unavailable")}</p>
            )}
          </Panel>
        </>
      )}
    </Frame>
  );
}
