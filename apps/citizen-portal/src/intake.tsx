import { z } from "zod";
import { Voice } from "./voice";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { MessageCircle, FileCheck2, Send, ShieldCheck } from "lucide-react";
import { api, ApiError } from "./api";
import {
  analysis,
  draft,
  grievance,
  preview,
  question,
  structuredIntake,
  structuredIntakeEligibility,
  workflow,
  type Draft,
  type Flow,
  type Locale,
  type Preview,
} from "./contracts";
import { useLang } from "./i18n";
import { Field, Frame, Notice, submit, useAction } from "./common";
import { Button } from "./components/ui/button";

function SpeakQuestion({text,language}:{text:string;language:Locale}) {
  const [voice,setVoice]=useState<SpeechSynthesisVoice>();
  useEffect(()=>{
    const synth=window.speechSynthesis;
    if (!synth) return;
    const update=()=>setVoice(synth.getVoices().find(v=>v.localService && v.lang.split(/[-_]/)[0]===language));
    update();
    synth.addEventListener("voiceschanged",update);
    return ()=>{ synth.removeEventListener("voiceschanged",update); synth.cancel(); };
  },[language,text]);
  if (!voice) return null;
  return <Button type="button" variant="secondary" onClick={()=>{
    const speech=new SpeechSynthesisUtterance(text);
    speech.voice=voice; speech.lang=voice.lang;
    window.speechSynthesis.cancel(); window.speechSynthesis.speak(speech);
  }}>{{en:"Read question aloud",hi:"प्रश्न सुनें",mr:"प्रश्न ऐका"}[language]}</Button>;
}

function ChatMessage({
  role,
  label,
  children,
}: {
  role: "system" | "assistant" | "citizen";
  label?: string;
  children: ReactNode;
}) {
  const align =
    role === "citizen" ? "ml-auto items-end text-right" : "mr-auto items-start";
  const bubble =
    role === "citizen"
      ? "rounded-2xl rounded-br-sm bg-gov-blue px-4 py-3 text-white shadow-sm"
      : role === "assistant"
        ? "rounded-2xl rounded-bl-sm border border-gov-border bg-gov-sky/80 px-4 py-3 text-gov-navy"
        : "rounded-lg bg-slate-100 px-3 py-2 text-sm text-gov-muted";
  return (
    <div className={`flex max-w-[92%] flex-col gap-1 ${align}`}>
      {label ? (
        <span className="text-[0.7rem] font-bold tracking-wide text-gov-muted uppercase">
          {label}
        </span>
      ) : null}
      <div className={bubble}>{children}</div>
    </div>
  );
}

function Editor({
  initial,
  onSave,
  busy,
}: {
  initial?: Draft;
  onSave: (x: {
    complaint_text: string;
    locality: string | null;
    taluka: string | null;
    language: Locale;
  }) => void;
  busy: boolean;
}) {
  const { t, locale } = useLang(),
    [text, setText] = useState(initial?.complaint_text ?? ""),
    [loc, setLoc] = useState(initial?.locality ?? ""),
    [area, setArea] = useState(initial?.taluka ?? ""),
    [lang, setLang] = useState<Locale>(initial?.language ?? locale);
  return (
    <form
      onSubmit={(e) =>
        submit(e, () => {
          if (text.trim())
            onSave({
              complaint_text: text.trim(),
              language: lang,
              locality: loc.trim() || null,
              taluka: area.trim() || null,
            });
        })
      }
    >
      {import.meta.env.VITE_PHASE10_LAB === "true" && (
        <Voice
          key={initial?.version ?? 0}
          language={lang}
          draft={initial}
          onUse={setText}
        />
      )}
      <Field label={t("description")}>
        <textarea
          required
          aria-describedby="description-guide"
          rows={5}
          maxLength={10000}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </Field>
      <p id="description-guide">{lang === "hi" ? "क्या हुआ और कब से? पानी की समस्या के लिए रिसाव, आपूर्ति या गुणवत्ता बताएं।" : lang === "mr" ? "काय झाले आणि कधीपासून? पाण्याच्या समस्येसाठी गळती, पुरवठा किंवा गुणवत्ता सांगा." : "What happened, and when did it start? For a water complaint, specify a leak, supply interruption or water quality problem."}</p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("locality") + " · " + t("optional")}>
          <input
            maxLength={255}
            value={loc}
            onChange={(e) => setLoc(e.target.value)}
          />
        </Field>
        <Field label={t("taluka") + " · " + t("optional")}>
          <input
            maxLength={255}
            value={area}
            onChange={(e) => setArea(e.target.value)}
          />
        </Field>
      </div>
      <Field label={t("language")}>
        <select
          value={lang}
          onChange={(e) => setLang(e.target.value as Locale)}
        >
          <option value="en">English</option>
          <option value="hi">हिन्दी</option>
          <option value="mr">मराठी</option>
        </select>
      </Field>
      <Button disabled={busy || !text.trim()}>
        <Send size={17} />
        {t("save")}
      </Button>
    </form>
  );
}
export function NewDraft() {
  const { t, locale } = useLang(),
    a = useAction(),
    nav = useNavigate();
  const [uncertain, setUncertain] = useState(false),
    [text, setText] = useState(""),
    [loc, setLoc] = useState(""),
    [area, setArea] = useState(""),
    [lang, setLang] = useState<Locale>(locale);
  return (
    <Frame title={t("submit")}>
      <div className="gov-card flex flex-col overflow-hidden">
        <div
          className="flex max-h-[min(62vh,540px)] flex-col gap-3 overflow-y-auto px-4 py-4"
          role="log"
          aria-live="polite"
        >
          <ChatMessage role="assistant" label={t("chatAssistant")}>
            {t("describeBody")}
          </ChatMessage>
          <ChatMessage role="system" label={t("private")}>
            {t("localNote")}
          </ChatMessage>
          <ChatMessage role="system">{t("chatStartHint")}</ChatMessage>
        </div>
        <div className="sticky bottom-0 border-t border-gov-border bg-white px-4 py-4">
          <form
            onSubmit={(e) =>
              submit(e, () => {
                if (!text.trim()) return;
                void a.act(async () => {
                  try {
                    const d = await api("/grievance-drafts", draft, {
                      method: "POST",
                      body: {
                        complaint_text: text.trim(),
                        language: lang,
                        locality: loc.trim() || null,
                        taluka: area.trim() || null,
                      },
                    });
                    nav("/draft/" + d.id, { replace: true });
                  } catch (e) {
                    if (
                      e instanceof ApiError &&
                      (e.status === 0 || e.status >= 500)
                    )
                      setUncertain(true);
                    throw e;
                  }
                });
              })
            }
          >
            {import.meta.env.VITE_PHASE10_LAB === "true" && (
              <Voice
                language={lang}
                onUse={(spoken) => setText((v) => (v ? v + "\n" + spoken : spoken))}
              />
            )}
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={t("locality") + " · " + t("optional")}>
                <input
                  maxLength={255}
                  value={loc}
                  onChange={(e) => setLoc(e.target.value)}
                />
              </Field>
              <Field label={t("taluka") + " · " + t("optional")}>
                <input
                  maxLength={255}
                  value={area}
                  onChange={(e) => setArea(e.target.value)}
                />
              </Field>
            </div>
            <Field label={t("description")}>
              <textarea
                required
                rows={4}
                maxLength={10000}
                placeholder={t("chatPlaceholder")}
                value={text}
                onChange={(e) => setText(e.target.value)}
              />
            </Field>
            <Field label={t("language")}>
              <select
                value={lang}
                onChange={(e) => setLang(e.target.value as Locale)}
              >
                <option value="en">English</option>
                <option value="hi">हिन्दी</option>
                <option value="mr">मराठी</option>
              </select>
            </Field>
            <Button disabled={a.pending || uncertain || !text.trim()}>
              <Send size={17} />
              {t("save")}
            </Button>
            <Notice error={a.error} />
            {uncertain && <Link to="/dashboard">{t("manual")}</Link>}
          </form>
        </div>
      </div>
    </Frame>
  );
}
export function DraftPage() {
  const { id } = useParams(),
    { t } = useLang();
  const q = useQuery({
    queryKey: ["draft", id],
    queryFn: ({ signal }) =>
      api("/grievance-drafts/" + encodeURIComponent(id ?? ""), draft, {
        signal,
      }),
    refetchOnReconnect: false,
  });
  return (
    <Frame title={t("submit")}>
      <Notice error={q.error} />
      {q.isPending && t("loading")}
      {q.data && <Conversation key={q.data.id} initial={q.data} />}
    </Frame>
  );
}
function Conversation({ initial }: { initial: Draft }) {
  const { t, label, locale } = useLang(),
    nav = useNavigate(),
    a = useAction(),
    [d, setD] = useState(initial),
    [editing, edit] = useState(false),
    [p, setP] = useState<Preview | null>(null),
    [agree, setAgree] = useState(false),
    [answer, setAnswer] = useState(""),
    [f, setF] = useState<Flow | null>(null),
    [history, setHistory] = useState<{ q: string; a: string }[]>([]),
    [lost, setLost] = useState(false),
    [ambiguous, setAmbiguous] = useState(false),
    [structuredSummary, setStructuredSummary] = useState<string | null>(null);
  const url = "/grievance-drafts/" + d.id,
    locked = ["abandoned", "confirmed"].includes(d.state);
  const qs = useQuery({
    queryKey: ["questions", d.id, d.version],
    enabled: !locked,
    queryFn: ({ signal }) =>
      api(url + "/clarifications", question.array(), { signal }),
  });
  const structured = useQuery({
    queryKey: ["structured-intake", d.id, d.version],
    enabled:
      import.meta.env.VITE_PHASE11_LAB === "true" && !locked && !editing,
    queryFn: ({ signal }) =>
      api(
        url +
          "/structured-intake/eligibility?version=" +
          encodeURIComponent(String(d.version)),
        structuredIntakeEligibility,
        { signal },
      ),
  });
  const names = useQuery({
    queryKey: ["proposal-labels",d.id,d.version],
    enabled: Boolean(p) && import.meta.env.VITE_CASEWORK_ENABLED === "true",
    queryFn: ({ signal }) => api("/casework/mine/drafts/" + d.id + "/proposal-labels",z.object({
      version:z.number(),category_id:z.uuid().nullable(),category:z.string().nullable(),
      department_id:z.uuid().nullable(),department:z.string().nullable(),
      advisory:z.discriminatedUnion("state",[
        z.object({state:z.literal("abstained")}),
        z.object({state:z.literal("proposed"),category:z.string(),department:z.string(),
          similarity:z.number(),requires_review:z.literal(true)})
      ]).optional()
    }),{signal})
  });
  const display = names.data?.version === d.version ? names.data : null;
  const active = f && f.outcome === "waiting",
    current = active ? qs.data?.find((x) => x.id === f.target) : qs.data?.[0];
  function clear() {
    setP(null);
    setAgree(false);
  }
  async function reload() {
    const fresh = await api(url, draft);
    setD(fresh);
    clear();
    setAnswer("");
  }
  function takeFlow(next: Flow) {
    setF(next);
    if (next.outcome === "registered" && next.registered_grievance)
      nav("/track/" + next.registered_grievance, { replace: true });
  }
  async function resume(
    decision: string,
    payload: Record<string, unknown> = {},
  ) {
    if (!f?.interrupt_id) throw new ApiError(409);
    try {
      const next = await api("/workflows/" + f.run + "/resume", workflow, {
        method: "POST",
        body: {
          decision,
          revision: f.revision,
          interrupt_id: f.interrupt_id,
          ...payload,
        },
      });
      takeFlow(next);
      return next;
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setLost(true);
      throw e;
    }
  }
  function work(fn: () => Promise<void>) {
    void a.act(async () => {
      try {
        await fn();
      } catch (e) {
        clear();
        if (e instanceof ApiError && e.status === 409) {
          await reload();
        }
        throw e;
      }
    });
  }
  useEffect(() => {
    setAnswer("");
  }, [current?.id]);
  async function getPreview() {
    const data = await api(url + "/preview", preview);
    setD(data.draft);
    setP(data);
    setAgree(false);
  }
  function respond(unknown: boolean) {
    if (!current) return;
    const q = current;
    work(async () => {
      const payload = {
        expected_version: d.version,
        unknown,
        ...(!unknown ? { answer: answer.trim() } : {}),
      };
      if (active) {
        await resume("clarify", { clarification: payload });
        await reload();
      } else {
        setD(
          await api(url + "/clarifications/" + q.id + "/answer", draft, {
            method: "POST",
            body: payload,
          }),
        );
      }
      setHistory((h) => [
        ...h,
        { q: q.question, a: unknown ? t("unknown") : answer.trim() },
      ]);
      setAnswer("");
      clear();
    });
  }
  async function confirm() {
    if (!p || !agree) return;
    const payload = {
      expected_version: p.draft.version,
      confirmed: true,
      preview_token: p.preview_token,
    };
    try {
      if (active) {
        await resume("confirm", { confirmation: payload });
        clear();
      } else {
        const g = await api(url + "/confirm", grievance, {
          method: "POST",
          body: payload,
        });
        nav("/track/" + g.id, { replace: true });
      }
    } catch (e) {
      if (e instanceof ApiError && (e.status === 0 || e.status >= 500))
        setAmbiguous(true);
      throw e;
    }
  }
  const showClarify =
    !locked &&
    !ambiguous &&
    !lost &&
    !editing &&
    (!f || (active && f.gate === "clarification"));
  const showConfirm =
    !locked &&
    !ambiguous &&
    !lost &&
    !editing &&
    (!f || (active && f.gate === "confirmation"));
  return (
    <div className="gov-card flex flex-col overflow-hidden">
      <div
        className="flex max-h-[min(62vh,540px)] flex-col gap-3 overflow-y-auto px-4 py-4"
        role="log"
        aria-live="polite"
      >
        <ChatMessage role="system" label={t("private")}>
          <ShieldCheck size={17} /> {t("localNote")}
        </ChatMessage>
        <ChatMessage role="citizen" label={t("chatYou")}>
          {d.complaint_text}
        </ChatMessage>
        {(structuredSummary ?? d.summary) && (
          <ChatMessage role="assistant" label={t("chatAssistant")}>
            <p className="gov-pill mb-2">{t("structuredSummary")}</p>
            <p>{structuredSummary ?? d.summary}</p>
          </ChatMessage>
        )}
        <p>
          <span className="gov-pill">{label(d.state)}</span>
        </p>
        {history.map((v, i) => (
          <div key={i}>
            <ChatMessage role="assistant" label={t("chatAssistant")}>
              {v.q}
            </ChatMessage>
            <ChatMessage role="citizen" label={t("chatYou")}>
              {v.a}
            </ChatMessage>
          </div>
        ))}
        {showClarify && current ? (
          <ChatMessage role="assistant" label={t("chatAssistant")}>
            <MessageCircle size={18} /> {current.question}
            <SpeakQuestion text={current.question} language={d.language}/>
          </ChatMessage>
        ) : showClarify ? (
          <ChatMessage role="assistant" label={t("chatAssistant")}>
            {qs.isPending ? t("loading") : t("review")}
          </ChatMessage>
        ) : null}
        {showConfirm && p ? (
          <div className="mr-auto max-w-[92%]">
            <span className="text-[0.7rem] font-bold tracking-wide text-gov-muted uppercase">
              {t("chatAssistant")}
            </span>
            <div className="mt-1 rounded-lg border border-gov-border bg-white p-4 shadow-sm">
                    {display?.advisory && <p className="notice" role="status">
                      {display.advisory.state === "proposed"
                        ? ({en:"Directory suggestion for review",hi:"समीक्षा के लिए विभाग का सुझाव",mr:"पडताळणीसाठी विभागाची सूचना"}[locale]
                          + " · " + display.advisory.category + " · " + display.advisory.department)
                        : {en:"The directory model could not suggest a clear match.",hi:"निर्देशिका में स्पष्ट मिलान नहीं मिला।",mr:"निर्देशिकेत स्पष्ट जुळणी सापडली नाही."}[locale]}
                    </p>}
              <dl>
                {(
                  [
                    [t("description"), p.draft.summary ?? p.draft.complaint_text],
                    [t("locality"), p.draft.locality],
                    [t("taluka"), p.draft.taluka],
                    [
                      t("category"),
                      (display?.category_id === p.classification.candidate_category_id ? display?.category : null) ?? p.classification.candidate_category_id ?? t("noProposal"),
                    ],
                    [
                      t("dept"),
                      (display?.department_id === p.classification.recommended_department_id ? display?.department : null) ?? p.classification.recommended_department_id ??
                        t("noProposal"),
                    ],
                    ...p.clarification_answers.map((x) => [
                      t(
                        x.question_type === "locality"
                          ? "locality"
                          : x.question_type === "taluka"
                            ? "taluka"
                            : "onset",
                      ),
                      x.is_unknown ? t("unknown") : x.answer,
                    ]),
                  ] as (string | null)[][]
                ).map(
                  ([k, v], i) =>
                    v && (
                      <div key={i}>
                        <dt>{k}</dt>
                        <dd>{v}</dd>
                      </div>
                    ),
                )}
              </dl>
              {p.draft.human_review_required && (
                <p className="gov-pill mt-3">{t("reviewNeeded")}</p>
              )}
            </div>
          </div>
        ) : null}
        <Notice error={a.error} />
        <Notice error={qs.error} />
        {locked || ambiguous || lost ? (
          <ChatMessage role="system" label={t("status")}>
            <>{lost && !ambiguous && <Button onClick={()=>work(async()=>{await reload();setF(null);setLost(false);setHistory([]);})}>{t("refresh")}</Button>}</><p>{lost ? t("lost") : ambiguous ? t("error") : label(d.state)}</p>
            <Link to="/dashboard">{t("manual")}</Link>
          </ChatMessage>
        ) : null}
        {!locked && !ambiguous && !lost && !editing && (
          <>
            {import.meta.env.VITE_WORKFLOW_ENABLED === "true" && (
              <ChatMessage role="assistant" label={t("workflow")}>
                <p>{t("workflowNote")}</p>
                {!f ? (
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Button
                      variant="secondary"
                      disabled={a.pending}
                      onClick={() =>
                        work(async () => {
                          clear();
                          takeFlow(
                            await api("/workflows", workflow, {
                              method: "POST",
                              body: { kind: "draft", resource: d.id },
                            }),
                          );
                        })
                      }
                    >
                      {t("start")}
                    </Button>
                  </div>
                ) : (
                  <>
                    <p aria-live="polite">{label(f.gate ?? f.outcome)}</p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <Button
                        variant="secondary"
                        disabled={a.pending}
                        onClick={() =>
                          work(async () => {
                            try {
                              takeFlow(await api("/workflows/" + f.run, workflow));
                            } catch (e) {
                              if (e instanceof ApiError && e.status === 404)
                                setLost(true);
                              throw e;
                            }
                          })
                        }
                      >
                        {t("refresh")}
                      </Button>
                      {active && (
                        <>
                          <Button
                            variant="secondary"
                            disabled={a.pending}
                            onClick={() =>
                              work(async () => {
                                await resume("recheck");
                                await reload();
                              })
                            }
                          >
                            {t("recheck")}
                          </Button>
                          <Button
                            variant="quiet"
                            disabled={a.pending}
                            onClick={() =>
                              work(async () => {
                                await resume("cancel");
                                clear();
                              })
                            }
                          >
                            {t("cancel")}
                          </Button>
                        </>
                      )}
                      {!active && <Link to="/dashboard">{t("manual")}</Link>}
                    </div>
                  </>
                )}
              </ChatMessage>
            )}
            {active && showConfirm && <Button variant="secondary" disabled={a.pending} onClick={()=>work(getPreview)}>{t("preview")}</Button>}
            {!f && (
              <div className="mt-2 flex flex-wrap gap-2">
                <Button
                  variant="secondary"
                  disabled={a.pending}
                  onClick={() => {
                    edit(!editing);
                    clear();
                  }}
                >
                  {t(editing ? "cancel" : "edit")}
                </Button>
                <Button
                  variant="secondary"
                  disabled={a.pending}
                  onClick={() =>
                    work(async () => {
                      const r = await api(url + "/analyze", analysis, {
                        method: "POST",
                        body: { expected_version: d.version },
                      });
                      setD(r.draft);
                      await getPreview();
                    })
                  }
                >
                  {t("analyze")}
                </Button>
                {structured.data?.eligible && (
                  <Button
                    variant="secondary"
                    disabled={a.pending}
                    title={t("structuredNote")}
                    onClick={() =>
                      work(async () => {
                        const r = await api(url + "/structured-intake", structuredIntake, {
                          method: "POST",
                          body: { expected_version: d.version },
                          headers: { "X-Structured-Intake-Consent": "explicit" },
                        });
                        setD(r.draft);
                        setStructuredSummary(r.advisory.summary);
                        await getPreview();
                      })
                    }
                  >
                    {t("structuredAnalyze")}
                  </Button>
                )}
                {showConfirm && (
                  <Button
                    variant="secondary"
                    disabled={a.pending}
                    onClick={() => work(getPreview)}
                  >
                    <FileCheck2 size={17} />
                    {t("preview")}
                  </Button>
                )}
              </div>
            )}
          </>
        )}
      </div>
      <div className="sticky bottom-0 border-t border-gov-border bg-white px-4 py-4">
        {editing ? (
          <Editor
            initial={d}
            busy={a.pending}
            onSave={(x) =>
              work(async () => {
                setD(
                  await api(url, draft, {
                    method: "PATCH",
                    body: { ...x, expected_version: d.version },
                  }),
                );
                edit(false);
                setHistory([]);
                clear();
              })
            }
          />
        ) : showClarify && current && !(showConfirm && p) ? (
          <form onSubmit={(e) => submit(e, () => respond(false))}>
            <Field label={t("answer")}>
              <input
                value={answer}
                onChange={(e) => setAnswer(e.target.value)}
                maxLength={255}
              />
            </Field>
            <div className="flex flex-wrap gap-2">
              <Button disabled={a.pending || !answer.trim()}>
                {t("send")}
              </Button>
              <Button
                type="button"
                variant="secondary"
                disabled={a.pending}
                onClick={() => respond(true)}
              >
                {t("unknown")}
              </Button>
            </div>
          </form>
        ) : showConfirm && p && !locked && !ambiguous && !lost ? (
          <>
            <label className="mt-3 flex items-start gap-2 text-sm text-gov-navy">
              <input
                type="checkbox"
                checked={agree}
                onChange={(e) => setAgree(e.target.checked)}
              />
              {t("agree")}
            </label>
            <Button disabled={!agree || a.pending} onClick={() => work(confirm)}>
              {t("confirm")}
            </Button>
          </>
        ) : null}
      </div>
    </div>
  );
}
