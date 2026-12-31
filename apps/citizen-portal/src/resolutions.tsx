import { FollowUp, liveRule } from "./livePolicy";
import { useNavigate } from "react-router-dom";
import { draft } from "./contracts";
import { Panel } from "./common";
import { Notifications } from "./notifications";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { api, ApiError, cache } from "./api";
import { useLang } from "./i18n";
import { Notice, Field, useAction } from "./common";
import { Button } from "./components/ui/button";
const revision = z.object({
  actor_type: z.enum(["HUMAN", "SYSTEM"]).optional(),
  id: z.uuid(),
  action: z.enum(["resolve", "accept", "dispute"]),
  version: z.number().int(),
  note: z.string().nullable(),
  at: z.string(),
});
const response = z.object({
  live:liveRule.nullish(),
  status: z.string(),
  version: z.number().int().positive(),
  progress:z.array(z.object({action:z.string(),at:z.string()})).optional(),
  service_target_days:z.number().nullable().optional(), department:z.string().nullable().optional(), deadline:z.string().nullable().optional(),
  routing_targets: z.array(z.object({id:z.uuid(), name:z.string()})).optional(),
  receipt_available: z.boolean().optional(),
  history: revision.array(),
});
function Refer({id,version}:{id:string;version:number}) {
  const { t } = useLang();
  const url="/casework/mine/"+id+"/referral", a=useAction(), [category,setCategory]=useState(""),
    [consent,setConsent]=useState(false), r=useQuery({queryKey:[url],queryFn:({signal})=>api(url,
      z.object({selected:z.string().nullable(),options:z.object({id:z.uuid(),label:z.string()}).array()}),{signal})});
  if (r.isPending) {
    return <Panel title="Clarify the service needed"><p>{t("loading")}</p></Panel>;
  }
  if (r.error) {
    return (
      <Panel title="Clarify the service needed">
        <Notice error={r.error} />
        <p className="text-sm text-gov-muted">
          Service referral is unavailable because this record cannot be accessed with the current account.
        </p>
      </Panel>
    );
  }
  if (r.data?.selected) {
    return (
      <Panel title="Clarify the service needed">
        <p>Your service referral is recorded for the intake reviewer.</p>
      </Panel>
    );
  }
  const options = r.data?.options ?? [];
  if (!options.length) {
    return (
      <Panel title="Clarify the service needed">
        <p className="text-sm text-gov-muted">
          No eligible services are currently available for referral on this record.
        </p>
      </Panel>
    );
  }
  const validCategory = options.some(o => o.id === category) ? category : "";
  return (
    <Panel title="Clarify the service needed">
      <Notice error={a.error} />
      <p className="mb-2 text-sm text-gov-muted">
        Selecting a service shares your suggested category with the intake coordinator and designated reviewer. It does not bypass policy or human review.
      </p>
      <Field label="Service">
        <select value={validCategory} onChange={e=>{setCategory(e.target.value);setConsent(false);}}>
          <option value="">Choose a service</option>
          {options.map(o=><option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
      </Field>
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/>
        <span>Share the department with the intake coordinator and the selected service with the designated reviewer.</span>
      </label>
      <Button disabled={!validCategory||!consent||a.pending} onClick={()=>a.act(async()=>{
        await api(url,z.object({recorded:z.literal(true)}),{method:"POST",body:{version,category:validCategory,consent}});
        await cache.invalidateQueries();
      })}>Send service referral</Button>
    </Panel>
  );
}
export function Resolutions({ id }: { id: string }) {
  const nav = useNavigate(), receipt = useAction();
  const [destination, setDestination] = useState("");
  const url = "/casework/mine/" + id,
    [page, setPage] = useState(0),
    { t, locale, date } = useLang(),
    query = useQuery({
      queryKey: [url, page],
      refetchInterval: import.meta.env.VITE_LIVE_POLICY==="true" ? 10000 : false,
      queryFn: ({ signal }) =>
        api(url + "/resolutions?limit=10&offset=" + 10 * page, response, {
          signal,
        }),
    }),
    [note, setNote] = useState(""),
    [choice, setChoice] = useState(""),
    [agree, setAgreed] = useState(false),
    [ambiguous, setUncertain] = useState(false),
    a = useAction(),
    tr = (en: string, hi: string, mr: string) =>
      locale === "hi" ? hi : locale === "mr" ? mr : en;
  const current = query.data?.history[0];
  const [seen, setReviewedVersion] = useState<number | null>(null);
  return (
    <>
      {import.meta.env.VITE_PHASE10_LAB === "true" && <Notifications id={id} />}
      <Notice error={query.error ?? a.error} />
      {query.isPending && t("loading")}
      {!query.isError && query.data && (
        <>
          {query.data.status==="awaiting_human_review" && <Refer id={id} version={query.data.version}/>}
          {query.data.live && <FollowUp key={id+query.data.live.version} rule={query.data.live} id={id}/>}
          <Panel title={tr("Case progress", "शिकायत की प्रगति", "तक्रारीची प्रगती")}>
            <dl className="tracking-facts">
              <dt>{tr("Responsible department","संबंधित विभाग","जबाबदार विभाग")}</dt><dd>{query.data.department ?? tr("Awaiting routing","विभाग चयन लंबित","विभाग निश्चित व्हायचा आहे")}</dd>
              <dt>{tr("Resolution deadline","समाधान की समय सीमा","निराकरणाची मुदत")}</dt><dd>{query.data.deadline ? date(query.data.deadline) : tr("No confirmed deadline yet","समय सीमा अभी तय नहीं है","मुदत अजून निश्चित नाही")}</dd>
              {query.data.service_target_days && <><dt>{tr("Catalog service target","सेवा लक्ष्य","सेवेचे लक्ष्य")}</dt><dd>{query.data.service_target_days} {tr("days","दिन","दिवस")}</dd></>}
              <dt>{tr("Current action","वर्तमान कार्रवाई","सध्याची कृती")}</dt><dd>{({
                awaiting_human_review:tr("Intake review and classification","प्रारंभिक समीक्षा और वर्गीकरण","प्राथमिक तपासणी आणि वर्गीकरण"),
                routed:tr("Department assignment","विभागीय आवंटन","विभागीय नेमणूक"),
                in_progress:tr("Officer investigation","अधिकारी जाँच","अधिकारी तपास"),
                resolved:tr("Review the resolution below","नीचे समाधान की समीक्षा करें","खालील निराकरण तपासा"),
                reopened:tr("Department follow-up","विभागीय पुनः जाँच","विभागीय पाठपुरावा"),
                closed:tr("Feedback recorded","प्रतिक्रिया दर्ज","अभिप्राय नोंदवला")
              } as Record<string,string>)[query.data.status] ?? tr("Registration recorded","पंजीकरण दर्ज","नोंदणी झाली")}</dd>
            </dl>
            {Boolean(query.data.progress?.length) && <ol className="timeline" aria-label={tr("Recorded actions","दर्ज कार्रवाई","नोंदवलेल्या कृती")}>
              {query.data.progress?.map((event,i)=><li key={i}><strong>{({
                route:tr("Classified and routed","वर्गीकृत और भेजा गया","वर्गीकरण करून पाठवले"),
                assign:tr("Officer assigned","अधिकारी नियुक्त","अधिकारी नियुक्त"),start:tr("Investigation started","जाँच शुरू","तपास सुरू"),
                resolve:tr("Resolution recorded","समाधान दर्ज","निराकरण नोंदवले"),accept:tr("Citizen accepted","नागरिक ने स्वीकारा","नागरिकाने स्वीकारले"),
                dispute:tr("Citizen disputed","नागरिक की आपत्ति","नागरिकाची हरकत"),transfer:tr("Department changed","विभाग बदला","विभाग बदलला")
              } as Record<string,string>)[event.action] ?? event.action}</strong><time>{date(event.at)}</time></li>)}</ol>}
          </Panel>
          {Boolean(query.data.routing_targets?.length) && (
            <Panel title={tr("Report incorrect routing","गलत विभाग की शिकायत","चुकीच्या विभागाची तक्रार")}>
              <Field label={tr("Requested department","अनुरोधित विभाग","अपेक्षित विभाग")}>
                <select value={destination} onChange={e => setDestination(e.target.value)}>
                  <option value="">—</option>
                  {query.data.routing_targets?.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
                </select>
              </Field>
              <Button disabled={!destination || receipt.pending || query.isFetching} onClick={() => receipt.act(async () => {
                const d = await api(url + "/routing-draft/" + destination, draft, {method:"POST"});
                nav("/draft/" + d.id);
              })}>{tr("Preview routing complaint","शिकायत का पूर्वावलोकन","तक्रारीचे पूर्वावलोकन")}</Button>
              <Notice error={receipt.error} />
            </Panel>
          )}
          {import.meta.env.VITE_PHASE11_LAB === "true" && query.data.receipt_available === true && !query.isFetching && (
            <Panel title="Replacement tracking receipt">
              <p>Request a digital copy of the tracking reference. Your original grievance keeps its status.</p>
              <Button disabled={receipt.pending} onClick={() => receipt.act(async () => {
                const d = await api("/casework/mine/" + id + "/receipt-draft", draft, { method: "POST" });
                nav("/draft/" + d.id);
              })}>Prepare receipt request</Button>
              <Notice error={receipt.error} />
            </Panel>
          )}
          {query.data.history.length === 0 && <p>{t("empty")}</p>}
          {query.data.history.map((h) => (
            <article key={h.id}>
              <strong>
                {h.action === "resolve" && h.actor_type === "SYSTEM" ? tr("Automated resolution", "स्वचालित समाधान", "स्वयंचलित निराकरण") : h.action === "resolve"
                  ? tr(
                      "Officer resolution",
                      "अधिकारी समाधान",
                      "अधिकाऱ्याचा निर्णय",
                    )
                  : h.action === "accept"
                    ? tr("Accepted", "स्वीकृत", "स्वीकारले")
                    : tr("Disputed", "आपत्ति", "हरकत")}
              </strong>
              <p>{h.note}</p>
              <time>{date(h.at)}</time>
            </article>
          ))}
          <div className="pager">
            <Button
              disabled={!page}
              onClick={() => {
                setPage(page - 1);
                setAgreed(false);
              }}
            >
              {t("prev")}
            </Button>
            <Button
              disabled={query.data.history.length < 10}
              onClick={() => {
                setPage(page + 1);
                setAgreed(false);
              }}
            >
              {t("next")}
            </Button>
          </div>
          {page === 0 &&
            query.data.status === "resolved" &&
            current?.action === "resolve" && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (
                    !agree ||
                    seen !== query.data.version ||
                    !choice ||
                    ambiguous
                  )
                    return;
                  void a.act(async () => {
                    try {
                      await api(
                        url + "/decisions",
                        z.object({
                          version: z.number(),
                          status: z.enum(["closed", "reopened"]),
                        }),
                        {
                          method: "POST",
                          body: {
                            action: choice,
                            confirmed: true,
                            version: seen,
                            resolution: current.id,
                            ...(note.trim() ? { note: note.trim() } : {}),
                          },
                        },
                      );
                      setNote("");
                      setChoice("");
                    } catch (e) {
                      if (
                        e instanceof ApiError &&
                        (e.status === 0 || e.status >= 500)
                      )
                        setUncertain(true);
                      throw e;
                    } finally {
                      setAgreed(false);
                      await cache.invalidateQueries();
                    }
                  });
                }}
              >
                <Field
                  label={tr("Your decision", "आपका निर्णय", "तुमचा निर्णय")}
                >
                  <select
                    value={choice}
                    onChange={(e) => {
                      setChoice(e.target.value);
                      setAgreed(false);
                    }}
                    required
                  >
                    <option value="">—</option>
                    <option value="accept">
                      {tr(
                        "Accept and close",
                        "स्वीकार करें और बंद करें",
                        "स्वीकारून बंद करा",
                      )}
                    </option>
                    <option value="dispute">
                      {tr(
                        "Dispute and reopen",
                        "आपत्ति और पुनः खोलें",
                        "हरकत घेऊन पुन्हा उघडा",
                      )}
                    </option>
                  </select>
                </Field>
                <Field
                  label={tr(
                    "Feedback or dispute reason",
                    "प्रतिक्रिया या आपत्ति का कारण",
                    "अभिप्राय किंवा हरकतीचे कारण",
                  )}
                >
                  <textarea
                    value={note}
                    maxLength={2000}
                    required={choice === "dispute"}
                    onChange={(e) => {
                      setNote(e.target.value);
                      setAgreed(false);
                    }}
                  />
                </Field>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={agree && seen === query.data.version}
                    onChange={(e) => {
                      setReviewedVersion(query.data.version);
                      setAgreed(e.target.checked);
                    }}
                  />
                  {tr(
                    "I confirm this decision",
                    "मैं इस निर्णय की पुष्टि करता/करती हूँ",
                    "मी या निर्णयाची पुष्टी करतो/करते",
                  )}
                </label>
                <Button
                  disabled={
                    !choice ||
                    !agree ||
                    seen !== query.data.version ||
                    a.pending ||
                    ambiguous
                  }
                >
                  {tr("Submit decision", "निर्णय भेजें", "निर्णय नोंदवा")}
                </Button>
              </form>
            )}
        </>
      )}
    </>
  );
}
