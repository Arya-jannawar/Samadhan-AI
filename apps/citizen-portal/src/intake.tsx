import { categories } from "./site/categories";
import { z } from "zod";
import { Voice } from "./voice";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Droplets, Waypoints, Lightbulb, AudioLines, Bot, MessageCircle, FileCheck2, Send, ShieldCheck, Files, ClipboardList, Shield, Mic } from "lucide-react";
import {
  AnonymousIntakePanel,
  ChatbotIntake,
  LocationConsentControl,
  VoiceAssistantPanel,
  WhatsAppIntakePanel,
  useCapabilities,
} from "./MultichannelHub";
import { api, ApiError, cache } from "./api";
import {
  agentIntakeEligibility,
  agentTurn,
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
import { SupportingFile, changeSupportingFile } from "./supportingFile";
import {
  BeforePhotoControl,
  type BeforePhotoPayload,
  type ConsentedLocationMeta,
  uploadBeforePhoto,
} from "./BeforePhotoControl";
import { rememberRegistration } from "./pendingRegistration";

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
      ? "rounded-xl rounded-br-sm product-primary px-4 py-3 text-white"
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
      <div className={`chat-message ${bubble}`}>{children}</div>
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
const whatsappReceipt = z.object({ draft_id: z.uuid() });

function RecentDrafts({ selected }: { selected?: string }) {
  const { t, label, date } = useLang();
  const recent = useQuery({
    queryKey: ["recent-drafts"],
    queryFn: ({ signal }) => api("/grievance-drafts?limit=8&offset=0", draft.array(), { signal }),
  });
  const unfinished = recent.data?.filter(row => !["confirmed", "abandoned"].includes(row.state));
  return <details className="chat-rail" open>
    <summary><Files size={16} />{t("drafts")}</summary>
    <Notice error={recent.error} />
    {recent.isPending && <p role="status">{t("loading")}</p>}
    {unfinished?.length === 0 && <p>{t("empty")}</p>}
    {unfinished?.map(row => <Link to={"/draft/" + row.id} key={row.id} aria-current={row.id === selected ? "page" : undefined}>
      <strong>{row.complaint_text}</strong><small>{label(row.state)} · {date(row.updated_at)}</small>
    </Link>)}
  </details>;
}

function DraftSnapshot({ text, locality, taluka, language, review }: {
  text: string; locality?: string | null; taluka?: string | null; language: Locale; review?: boolean;
}) {
  const { t, tr } = useLang();
  return <details className="chat-rail chat-snapshot" open>
    <summary><ClipboardList size={16} />{tr("Grievance draft", "शिकायत का मसौदा", "तक्रारीचा मसुदा")}</summary>
    <dl>{[
      [t("language"), { en: "English", hi: "हिन्दी", mr: "मराठी" }[language]],
      [t("description"), text],
      [t("locality"), locality],
      [t("taluka"), taluka],
    ].map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value || tr("Not provided", "जानकारी नहीं दी गई", "माहिती दिलेली नाही")}</dd></div>)}</dl>
    {review && import.meta.env.VITE_AGENT_AUTOPILOT !== "true" && (
      <p className="product-status" data-state="awaiting_human_review">{t("reviewNeeded")}</p>
    )}
  </details>;
}

export function NewDraft({ whatsapp = false, voiceMode = false }: { whatsapp?: boolean; voiceMode?: boolean }) {
  const { t, locale, tr } = useLang(),
    a = useAction(),
    nav = useNavigate();
  const messageId = useRef<string>(null);
  const [retryMessage, setRetryMessage] = useState(false);
  const [params] = useSearchParams();
  const suggestion = categories.find(([id]) => id === params.get("category"));
  const sandboxTitle = { en: "WhatsApp sandbox", hi: "WhatsApp सैंडबॉक्स", mr: "WhatsApp सँडबॉक्स" }[locale];
  const sandboxNote = {
    en: "Simulate a WhatsApp message with fictional details. Then review and confirm your draft in the citizen portal. This demo sends no messages to WhatsApp.",
    hi: "काल्पनिक जानकारी के साथ WhatsApp संदेश का परीक्षण करें। फिर नागरिक पोर्टल में मसौदे की समीक्षा और पुष्टि करें। यह डेमो WhatsApp पर कोई संदेश नहीं भेजता।",
    mr: "काल्पनिक माहितीसह WhatsApp संदेशाची चाचणी करा. नंतर नागरिक पोर्टलमध्ये मसुदा तपासा आणि पुष्टी करा. या डेमोमधून WhatsApp वर संदेश पाठवला जात नाही.",
  }[locale];
  const [uncertain, setUncertain] = useState(false),
    [mode, setMode] = useState<"manual" | "chatbot" | "voice" | "whatsapp" | "anonymous">(
      voiceMode ? "voice" : "manual",
    ),
    caps = useCapabilities(),
    [text, setText] = useState(""),
    [loc, setLoc] = useState(""),
    [area, setArea] = useState(""),
    [lang, setLang] = useState<Locale>(locale),
    [gateNotice, setGateNotice] = useState(""),
    [consentedMeta, setConsentedMeta] = useState<ConsentedLocationMeta | null>(null),
    [beforePhoto, setBeforePhoto] = useState<BeforePhotoPayload | null>(null);
  return (
    <Frame wide title={whatsapp ? sandboxTitle : voiceMode ? tr("Voice assistant", "वॉइस सहायक", "आवाज सहाय्यक") : t("submit")}>
      <div className="intake-layout">
      <div className="gov-card intake-card">
        {!whatsapp && (
          <div className="mb-5 flex flex-wrap gap-2 border-b border-gov-border pb-4" role="tablist" aria-label={tr("Submission channels", "शिकायत के माध्यम", "तक्रार नोंदणीचे माध्यम")}>
            {([
              ["manual", FileCheck2, tr("Manual form", "सामान्य फॉर्म", "साधा फॉर्म")],
              ["chatbot", Bot, tr("AI Chatbot", "AI चैटबॉट", "AI चॅटबॉट")],
              ["voice", Mic, tr("Voice assistant", "वॉइस सहायक", "आवाज सहाय्यक")],
              ["whatsapp", MessageCircle, "WhatsApp"],
              ["anonymous", Shield, tr("Anonymous", "गुमनाम", "निनावी")],
            ] as const).map(([key, Icon, labelText]) => (
              <Button
                key={key}
                type="button"
                role="tab"
                aria-selected={mode === key}
                variant={mode === key ? "primary" : "secondary"}
                onClick={() => setMode(key)}
              >
                <Icon size={15} />
                {labelText}
              </Button>
            ))}
          </div>
        )}
        {!whatsapp && mode === "chatbot" ? (
          <ChatbotIntake onRegistered={(gid) => nav("/track/" + gid)} />
        ) : !whatsapp && mode === "voice" ? (
          <VoiceAssistantPanel
            sttConfigured={Boolean(caps.data?.voice.stt_configured)}
            twilioConfigured={Boolean(caps.data?.voice.twilio_configured)}
            onUseTranscript={(spoken, l, vLoc, vTaluka) => {
              setText(spoken);
              setLang(l);
              if (vLoc) setLoc(vLoc);
              if (vTaluka) setArea(vTaluka);
              setMode("manual");
            }}
          />
        ) : !whatsapp && mode === "whatsapp" ? (
          <WhatsAppIntakePanel />
        ) : !whatsapp && mode === "anonymous" ? (
          <AnonymousIntakePanel />
        ) : (
        <>
        <div className="chat-welcome">
          <span className="tile-icon">{voiceMode ? <AudioLines/> : <Bot/>}</span>
          <div>
            <h2>{voiceMode ? tr("Dictate your grievance", "बोलकर शिकायत दर्ज करें", "बोलून तक्रार नोंदवा") : tr("How can we help you today?", "आज हम आपकी क्या मदद कर सकते हैं?", "आज आम्ही तुम्हाला कशी मदत करू शकतो?")}</h2>
            {suggestion && !whatsapp && !voiceMode && <span className="gov-pill">
              {tr("Suggested topic", "सुझाया गया विषय", "सुचवलेला विषय")} · {tr(suggestion[2], suggestion[3], suggestion[4])}
            </span>}
            <p>{whatsapp ? sandboxNote : t("describeBody")}</p>
          </div>
        </div>
          <form
            onSubmit={(e) =>
              submit(e, () => {
                if (!text.trim()) return;
                void a.act(async () => {
                  try {
                    const fields = {
                      complaint_text: text.trim(),
                      language: lang,
                      locality: loc.trim() || null,
                      taluka: area.trim() || null,
                    };
                    if (whatsapp) {
                      messageId.current ??= crypto.randomUUID();
                      setRetryMessage(true);
                      const receipt = await api("/whatsapp-sandbox/messages", whatsappReceipt, {
                        method: "POST",
                        body: { ...fields, message_id: messageId.current },
                      });
                      nav("/draft/" + receipt.draft_id, { replace: true });
                    } else {
                      setGateNotice("");
                      try {
                        const gate = await api(
                          "/omnichannel/intent-gate",
                          z.object({
                            intent_class: z.string(),
                            allow_draft_creation: z.boolean(),
                            reply: z.string(),
                          }),
                          {
                            method: "POST",
                            body: {
                              text: fields.complaint_text,
                              channel: "web",
                              preferred_language: lang,
                              has_active_draft: false,
                            },
                          },
                        );
                        if (!gate.allow_draft_creation) {
                          setGateNotice(gate.reply);
                          return;
                        }
                      } catch (gateErr) {
                        if (
                          !(gateErr instanceof ApiError && gateErr.status === 404) &&
                          !(gateErr instanceof z.ZodError)
                        ) {
                          throw gateErr;
                        }
                      }
                      const d = await api("/grievance-drafts", draft, { method: "POST", body: fields });
                      if (beforePhoto) {
                        await uploadBeforePhoto(
                          "/supporting-files/drafts/" + d.id + "/before-photo",
                          beforePhoto,
                        );
                      }
                      nav("/draft/" + d.id, { replace: true });
                    }
                  } catch (e) {
                    if (
                      !whatsapp &&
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
            <fieldset className="intake-fields" disabled={a.pending || retryMessage}>
              {gateNotice && (
                <p role="status" className="mb-3 rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
                  {gateNotice}
                </p>
              )}
              {import.meta.env.VITE_PHASE10_LAB === "true" && (
                <details className="chat-voice" open={voiceMode || undefined}>
                <summary><AudioLines size={14} />{tr("Add voice input", "आवाज जोड़ें", "आवाज जोडा")}</summary>
                <Voice
                  language={lang}
                  onUse={(spoken) => setText((v) => (v ? v + "\n" + spoken : spoken))}
                />
                </details>
              )}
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
            {!voiceMode && !whatsapp && !suggestion && !text && <div className="chat-prompts">
              {([
                [Droplets, tr("Water supply has stopped in my locality.", "मेरे इलाके में पानी आना बंद हो गया है।", "माझ्या परिसरात पाणीपुरवठा बंद आहे.")],
                [Waypoints, tr("There is a pothole on my road.", "मेरी सड़क पर गड्ढा है।", "माझ्या रस्त्यावर खड्डा आहे.")],
                [Lightbulb, tr("The streetlights are not working.", "सड़क की बत्तियाँ काम नहीं कर रही हैं।", "रस्त्यावरील दिवे बंद आहेत.")],
              ] as const).map(([Icon, message]) =>
                <Button key={message} type="button" variant="secondary" onClick={() => setText(message)}>
                  <Icon size={16} />{message}
                </Button>)}
            </div>}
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
              {!whatsapp && (
                <>
                <LocationConsentControl
                  onLocationMeta={setConsentedMeta}
                  onSuggestions={(s) => {
                    if (s.locality) setLoc((prev) => (prev.trim() ? prev : s.locality ?? ""));
                    const tVal = s.taluka ?? s.district;
                    if (tVal) setArea((prev) => (prev.trim() ? prev : tVal));
                  }}
                />
                <BeforePhotoControl
                  consentedLocation={consentedMeta}
                  localityText={loc}
                  value={beforePhoto}
                  onChange={setBeforePhoto}
                  disabled={a.pending || retryMessage}
                />
                </>
              )}
              <Field label={t("language")}>
                <select value={lang} onChange={(e) => setLang(e.target.value as Locale)}>
                  <option value="en">English</option>
                  <option value="hi">हिन्दी</option>
                  <option value="mr">मराठी</option>
                </select>
              </Field>
            </fieldset>
            <div className="intake-actions">
            <Button disabled={a.pending || uncertain || !text.trim()}>
              <Send size={17} />
              {t(retryMessage ? "retry" : "save")}
            </Button>
            </div>
            <Notice error={a.error} />
            {uncertain && <Link to="/dashboard">{t("manual")}</Link>}
          </form>
        </>
        )}
      </div>
      <aside className="intake-sidebar">
        <DraftSnapshot text={text} locality={loc} taluka={area} language={lang} />
        <RecentDrafts />
        {whatsapp ? (
          <Link to="/track">{t("track")}</Link>
        ) : import.meta.env.VITE_PHASE10_LAB === "true" ? (
          <Link to="/whatsapp-sandbox"><MessageCircle size={16}/>{sandboxTitle}</Link>
        ) : null}
      </aside>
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
    <Frame wide title={t("submit")}>
      <Notice error={q.error} />
      {q.isPending && t("loading")}
      {q.data && <Conversation key={q.data.id} initial={q.data} />}
    </Frame>
  );
}
type AgentChatTurn = { role: "assistant" | "citizen"; content: string };

function Conversation({ initial }: { initial: Draft }) {
  const agentOn = import.meta.env.VITE_AGENT_INTAKE === "true",
    { t, label, locale, tr } = useLang(),
    nav = useNavigate(),
    a = useAction(),
    [d, setD] = useState(initial),
    [editing, edit] = useState(false),
    [p, setP] = useState<Preview | null>(null),
    [agree, setAgree] = useState(false),
    [answer, setAnswer] = useState(""),
    [f, setF] = useState<Flow | null>(null),
    [history, setHistory] = useState<{ q: string; a: string }[]>([]),
    [agentChat, setAgentChat] = useState<AgentChatTurn[]>([]),
    [lost, setLost] = useState(false),
    [ambiguous, setAmbiguous] = useState(false),
    [structuredSummary, setStructuredSummary] = useState<string | null>(null);
  const url = "/grievance-drafts/" + d.id,
    locked = ["abandoned", "confirmed"].includes(d.state);
  const agentEligible = useQuery({
    queryKey: ["agent-intake", d.id, d.version],
    enabled: agentOn && !locked && !editing,
    queryFn: ({ signal }) =>
      api(
        url + "/agent/eligibility?version=" + encodeURIComponent(String(d.version)),
        agentIntakeEligibility,
        { signal },
      ),
  });
  const agentAvailable = agentOn && Boolean(agentEligible.data?.eligible);
  const agentActive = agentAvailable && agentChat.length > 0;
  const qs = useQuery({
    queryKey: ["questions", d.id, d.version],
    enabled: !locked && !agentActive,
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
  async function applyAgentTurn(message: string | null, version: number, chat: AgentChatTurn[]) {
    const r = await api(url + "/agent/turn", agentTurn, {
      headers: { "X-Agent-Intake-Consent": "explicit" },
      method: "POST",
      body: {
        expected_version: version,
        citizen_message: message,
        history: [],
      },
    });
    setD(r.draft);
    const nextChat: AgentChatTurn[] =
      message === null
        ? [{ role: "assistant", content: r.assistant_message }]
        : [
            ...chat,
            { role: "citizen", content: message },
            { role: "assistant", content: r.assistant_message },
          ];
    setAgentChat(nextChat);
    if (r.status === "ready_for_preview" && r.preview) {
      setP(r.preview);
      setAgree(false);
    } else {
      clear();
    }
    return r;
  }
  function sendAgentReply() {
    const text = answer.trim();
    if (!text) return;
    const version = d.version;
    const chat = agentChat;
    work(async () => {
      setAnswer("");
      await applyAgentTurn(text, version, chat);
    });
  }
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
      confirmed: true as const,
      preview_token: p.preview_token,
    };
    let settle: ReturnType<typeof rememberRegistration> | undefined;
    let keepPending = false;
    try {
      try {
        settle = rememberRegistration(d.id, payload, active ? f : undefined);
      } catch (error) {
        if (!navigator.onLine) throw error;
      }
      if (!navigator.onLine) {
        keepPending = true;
        setAmbiguous(true);
        return;
      }
      if (active) {
        await resume("confirm", { confirmation: payload });
        clear();
      } else {
        const g = await api(url + "/confirm", grievance, {
          method: "POST",
          body: payload,
        });
        nav("/track/" + g.id, {
          replace: true,
          state: { pipeline: import.meta.env.VITE_AGENT_AUTOPILOT === "true" },
        });
      }
    } catch (e) {
      if (e instanceof ApiError && (e.status === 0 || e.status >= 500)) {
        setAmbiguous(true);
        if (settle) {
          keepPending = true;
          return;
        }
      }
      throw e;
    } finally {
      settle?.(keepPending);
    }
  }
  const showClarify =
    !agentActive &&
    !locked &&
    !ambiguous &&
    !lost &&
    !editing &&
    (!f || (active && f.gate === "clarification") || (active && f.gate === "classification_review"));
  const showAgentChat =
    agentActive && !locked && !ambiguous && !lost && !editing && !p;
  const showConfirm =
    !locked &&
    !ambiguous &&
    !lost &&
    !editing &&
    (!f || (active && f.gate === "confirmation"));
  const supportingPath = "/supporting-files/drafts/" + d.id;
  return (
    <div className="chat-layout">
      <RecentDrafts selected={d.id} />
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
        {showAgentChat &&
          agentChat.map((turn, i) => (
            <ChatMessage
              key={i}
              role={turn.role === "citizen" ? "citizen" : "assistant"}
              label={turn.role === "citizen" ? t("chatYou") : t("chatAssistant")}
            >
              {turn.content}
              {turn.role === "assistant" ? (
                <SpeakQuestion text={turn.content} language={d.language} />
              ) : null}
            </ChatMessage>
          ))}
        {agentAvailable && !agentActive && !editing && !p && !f && !locked && !lost && !ambiguous && (
          <div>
            <p>{tr(
              "Optional AI sends the issue code, language and whether you supplied a location or reply to the provider.",
              "वैकल्पिक एआई सेवा को समस्या का कोड, भाषा और स्थान या उत्तर दिया गया है या नहीं, यह जानकारी मिलेगी।",
              "पर्यायी एआय सेवेला समस्या कोड, भाषा आणि ठिकाण किंवा उत्तर दिले आहे का ही माहिती मिळेल.",
            )}</p>
            <Button disabled={a.pending} onClick={() => void a.act(async () => {
              await applyAgentTurn(null, d.version, []);
            })}>
              {tr("Allow and start AI assistance", "अनुमति दें और एआई सहायता शुरू करें", "परवानगी द्या आणि एआय मदत सुरू करा")}
            </Button>
          </div>
        )}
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
            {import.meta.env.VITE_WORKFLOW_ENABLED === "true" && !agentActive && (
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
                    {f.gate === "classification_review" && (
                      <p className="mt-2 text-sm text-gov-muted">{t("classificationReviewNote")}</p>
                    )}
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
            {agentActive && !editing && !p && (
              <div className="mt-2 flex flex-wrap gap-2">
                <Button
                  variant="secondary"
                  disabled={a.pending}
                  onClick={() => {
                    edit(true);
                    setAgentChat([]);
                    clear();
                  }}
                >
                  {t("edit")}
                </Button>
              </div>
            )}
            {!f && !agentActive && (
              <div className="mt-2 flex flex-wrap gap-2">
                <Button
                  variant="secondary"
                  disabled={a.pending}
                  onClick={() => {
                    edit(!editing);
                    clear();
                    setAgentChat([]);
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
        ) : showAgentChat && agentChat.length > 0 ? (
          <form onSubmit={(e) => submit(e, sendAgentReply)}>
            <Field label={tr("Locality, taluka", "इलाका, तालुका", "परिसर, तालुका")}>
              <input
                value={answer}
                onChange={(e) => setAnswer(e.target.value)}
                maxLength={2000}
              />
            </Field>
            <Button disabled={a.pending || !answer.trim()}>{t("send")}</Button>
          </form>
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
      <aside className="chat-draft-column">
        <DraftSnapshot text={d.complaint_text} locality={d.locality} taluka={d.taluka} language={d.language} review={d.human_review_required} />
        {import.meta.env.VITE_PHASE10_LAB === "true" && (
          <SupportingFile path={supportingPath} version={d.version} busy={a.pending}
            onChange={
              !locked && !ambiguous && !lost && !editing && !(active && f)
                ? (method, file) => {
                    const version = d.version;
                    work(async () => {
                      const fresh = await changeSupportingFile(
                        supportingPath,
                        version,
                        method,
                        file,
                      );
                      setD(fresh);
                      clear();
                      await cache.invalidateQueries({ queryKey: ["supporting-file"] });
                      await cache.invalidateQueries({ queryKey: ["agent-intake"] });
                    });
                  }
                : undefined
            }
          />
        )}
      </aside>
    </div>
  );
}
