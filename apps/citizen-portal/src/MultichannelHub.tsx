import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import {
  Bot,
  Mic,
  Square,
  Volume2,
  Mail,
  Shield,
  Copy,
  Check,
  Send,
  ExternalLink,
  Trash2,
  MapPin,
} from "lucide-react";
import { api, session } from "./api";
import { useLang } from "./i18n";
import { Field, Notice, Panel, submit, useAction } from "./common";
import { Button } from "./components/ui/button";
import { draft, grievance, preview, type Draft, type Locale, type Preview } from "./contracts";

export const capabilitiesSchema = z.object({
  chatbot: z.object({ available: z.boolean(), llm_configured: z.boolean() }),
  voice: z.object({
    browser_supported: z.boolean(),
    stt_configured: z.boolean(),
    twilio_configured: z.boolean(),
  }),
  whatsapp: z.object({
    enabled: z.boolean(),
    business_number: z.string().nullable(),
    templates_approved: z.boolean(),
  }),
  email: z.object({
    enabled: z.boolean(),
    mailbox: z.string().nullable(),
  }),
  anonymous: z.object({ available: z.boolean() }),
  casework: z.object({ available: z.boolean() }),
});

export type Capabilities = z.infer<typeof capabilitiesSchema>;

export function useCapabilities() {
  return useQuery({
    queryKey: ["omnichannel-capabilities"],
    queryFn: ({ signal }) => api("/omnichannel/capabilities", capabilitiesSchema, { signal }),
    staleTime: 30_000,
  });
}

const locationConsentSchema = z.object({
  accepted: z.boolean(),
  broad_latitude: z.number(),
  broad_longitude: z.number(),
  precision: z.string(),
  inaccurate: z.boolean(),
  suggested_locality: z.string().nullable().optional(),
  suggested_taluka: z.string().nullable().optional(),
  suggested_district: z.string().nullable().optional(),
  geocode_status: z.string().optional(),
  attribution: z.string().optional(),
  note: z.string(),
});

export type LocationSuggestions = {
  locality: string | null;
  taluka: string | null;
  district: string | null;
};

export function LocationConsentControl({
  onAccepted,
  onSuggestions,
  onLocationMeta,
}: {
  onAccepted?: () => void;
  onSuggestions?: (s: LocationSuggestions) => void;
  onLocationMeta?: (meta: {
    latitude: number;
    longitude: number;
    accuracy_m: number | null;
    coarse_locality: string | null;
  }) => void;
}) {
  const { tr } = useLang();
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [suggestionLine, setSuggestionLine] = useState("");
  const [error, setError] = useState("");

  function requestLocation() {
    setError("");
    setStatus("");
    setSuggestionLine("");
    if (!("geolocation" in navigator)) {
      setError(tr("Device location is unavailable. Please enter locality and taluka manually.", "उपकरण स्थान उपलब्ध नहीं है। कृपया इलाका और तालुका लिखें।", "डिव्हाइस लोकेशन उपलब्ध नाही. कृपया परिसर आणि तालुका लिहा."));
      return;
    }
    setBusy(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        void (async () => {
          try {
            const res = await api("/omnichannel/location-consent", locationConsentSchema, {
              method: "POST",
              body: {
                consent: "explicit",
                latitude: pos.coords.latitude,
                longitude: pos.coords.longitude,
                accuracy_m: Number.isFinite(pos.coords.accuracy) ? pos.coords.accuracy : null,
              },
            });
            setStatus(
              res.inaccurate
                ? tr(
                    "Approximate location attached (low accuracy — please enter locality and taluka manually).",
                    "अनुमानित स्थान जोड़ा गया (कम सटीकता — कृपया इलाका और तालुका लिखें)।",
                    "अंदाजे ठिकाण जोडले (कमी अचूकता — कृपया परिसर आणि तालुका लिहा).",
                  )
                : tr(
                    "Approximate location attached (about 1 km precision).",
                    "अनुमानित स्थान जोड़ा गया (लगभग 1 किमी सटीकता)।",
                    "अंदाजे ठिकाण जोडले (सुमारे १ किमी अचूकता).",
                  ),
            );
            const parts = [res.suggested_locality, res.suggested_taluka, res.suggested_district].filter(Boolean);
            if (parts.length > 0) {
              setSuggestionLine(
                tr(
                  `Suggested area: ${parts.join(", ")} (${res.attribution ?? "© OpenStreetMap contributors"}) — please review or edit.`,
                  `सुझाया गया क्षेत्र: ${parts.join(", ")} (${res.attribution ?? "© OpenStreetMap contributors"}) — कृपया जाँचें या बदलें।`,
                  `सुचवलेला परिसर: ${parts.join(", ")} (${res.attribution ?? "© OpenStreetMap contributors"}) — कृपया तपासा किंवा बदला.`,
                ),
              );
              onSuggestions?.({
                locality: res.suggested_locality ?? null,
                taluka: res.suggested_taluka ?? null,
                district: res.suggested_district ?? null,
              });
            } else {
              setSuggestionLine(
                tr(
                  "Area names could not be identified automatically — please enter locality and taluka manually.",
                  "क्षेत्र के नाम स्वतः पहचाने नहीं जा सके — कृपया इलाका और तालुका लिखें।",
                  "परिसराची नावे आपोआप ओळखता आली नाहीत — कृपया परिसर आणि तालुका लिहा.",
                ),
              );
            }
            onLocationMeta?.({
              latitude: pos.coords.latitude,
              longitude: pos.coords.longitude,
              accuracy_m: Number.isFinite(pos.coords.accuracy) ? pos.coords.accuracy : null,
              coarse_locality: res.suggested_locality ?? null,
            });
            onAccepted?.();
          } catch {
            setError(tr("Could not validate location. Enter locality and taluka manually.", "स्थान सत्यापित नहीं हो सका। इलाका और तालुका लिखें।", "लोकेशन पडताळता आले नाही. परिसर आणि तालुका लिहा."));
          } finally {
            setBusy(false);
          }
        })();
      },
      (err) => {
        setBusy(false);
        if (err.code === 1) {
          setError(tr("Location permission denied. You can enter locality and taluka manually.", "स्थान की अनुमति अस्वीकृत। आप इलाका और तालुका लिख सकते हैं।", "लोकेशन परवानगी नाकारली. तुम्ही परिसर आणि तालुका लिहू शकता."));
        } else if (err.code === 3) {
          setError(tr("Location request timed out. Enter locality and taluka manually.", "स्थान अनुरोध समय समाप्त। इलाका और तालुका लिखें।", "लोकेशन वेळ संपली. परिसर आणि तालुका लिहा."));
        } else {
          setError(tr("Location unavailable. Enter locality and taluka manually.", "स्थान उपलब्ध नहीं। इलाका और तालुका लिखें।", "लोकेशन उपलब्ध नाही. परिसर आणि तालुका लिहा."));
        }
      },
      { enableHighAccuracy: false, timeout: 8000, maximumAge: 60000 },
    );
  }

  return (
    <div className="space-y-1.5 rounded-lg border border-gov-border bg-slate-50/70 p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-gov-muted">
          {tr(
            "Optional: Clicking 'Use my current location' shares only approximate (~1 km) coordinates with OpenStreetMap Nominatim to suggest locality, taluka, and district. You can decline and enter them manually.",
            "वैकल्पिक: 'मेरा वर्तमान स्थान उपयोग करें' पर क्लिक करने से इलाका, तालुका और ज़िला सुझाने के लिए केवल अनुमानित (~1 किमी) निर्देशांक OpenStreetMap Nominatim के साथ साझा किए जाते हैं।",
            "ऐच्छिक: 'माझे सध्याचे ठिकाण वापरा' वर क्लिक केल्यास परिसर, तालुका आणि जिल्हा सुचवण्यासाठी फक्त अंदाजे (~१ किमी) निर्देशांक OpenStreetMap Nominatim सोबत शेअर केले जातात.",
          )}
        </span>
        <Button type="button" variant="secondary" disabled={busy} onClick={requestLocation}>
          <MapPin size={14} />
          {busy
            ? tr("Locating…", "खोज रहा है…", "शोधत आहे…")
            : tr("Use my current location", "मेरा वर्तमान स्थान उपयोग करें", "माझे सध्याचे ठिकाण वापरा")}
        </Button>
      </div>
      {status && <p className="font-medium text-emerald-700">{status}</p>}
      {suggestionLine && <p className="text-gov-navy">{suggestionLine}</p>}
      {error && <p className="font-medium text-amber-700">{error}</p>}
    </div>
  );
}

const intentGateSchema = z.object({
  intent_class: z.enum([
    "VALID_GRIEVANCE",
    "INCOMPLETE_GRIEVANCE",
    "GREETING",
    "UNRELATED",
    "AMBIGUOUS",
    "MALFORMED_OR_EMPTY",
    "FOLLOW_UP_ANSWER",
  ]),
  intent: z.enum(["valid_grievance", "incomplete_grievance", "out_of_scope", "nonsense", "uncertain"]).optional(),
  reason_code: z.string().optional(),
  confidence: z.number(),
  language: z.enum(["en", "hi", "mr"]),
  reply_style: z.string(),
  allow_draft_creation: z.boolean(),
  reply: z.string(),
  next_action: z.enum(["continue_intake", "ask_followup", "show_reply", "human_review"]).optional(),
  source: z.string(),
});

const chatIntakeSchema = z.object({
  intent_class: z.string(),
  intent: z.string().optional(),
  reason_code: z.string().optional(),
  confidence: z.number(),
  language: z.enum(["en", "hi", "mr"]),
  reply: z.string(),
  next_action: z.string().optional(),
  draft: draft.nullable(),
  preview: preview.nullable(),
  missing_information: z.array(z.string()),
  ollama_used: z.boolean(),
  rag_used: z.boolean(),
});

type ChatTurn = { role: "assistant" | "citizen"; text: string };

export function ChatbotIntake({
  onRegistered,
}: {
  onRegistered?: (grievanceId: string) => void;
}) {
  const { locale, tr, t } = useLang();
  const [lang, setLang] = useState<Locale>(locale);
  const [input, setInput] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([
    {
      role: "assistant",
      text: tr(
        "Hello! Describe your civic issue in English, Hindi, or Marathi. I will ask for any missing details and let you review before submitting.",
        "नमस्ते! अपनी समस्या हिंदी, अंग्रेज़ी या मराठी में लिखें। मैं ज़रूरी जानकारी पूछूँगा और जमा करने से पहले समीक्षा कराऊँगा।",
        "नमस्कार! तुमची तक्रार मराठी, हिंदी किंवा इंग्रजीत लिहा. मी आवश्यक माहिती विचारेन आणि नोंदणीपूर्वी पडताळणी दाखवेन.",
      ),
    },
  ]);
  const [activeDraft, setActiveDraft] = useState<Draft | null>(null);
  const [draftPreview, setDraftPreview] = useState<Preview | null>(null);
  const [loc, setLoc] = useState("");
  const [taluka, setTaluka] = useState("");
  const [agree, setAgree] = useState(false);
  const [registeredRef, setRegisteredRef] = useState<string | null>(null);
  const a = useAction();

  function addTurn(role: "assistant" | "citizen", text: string) {
    setTurns((prev) => [...prev, { role, text }]);
  }

  function handleSend() {
    const msg = input.trim();
    if (!msg) return;
    setInput("");
    addTurn("citizen", msg);

    void a.act(async () => {
      const res = await api("/omnichannel/chat-intake", chatIntakeSchema, {
        method: "POST",
        body: {
          text: msg,
          preferred_language: lang,
          active_draft_id: activeDraft?.id ?? null,
          locality: loc.trim() || null,
          taluka: taluka.trim() || null,
        },
      });
      if (res.draft) {
        setActiveDraft(res.draft);
      }
      if (res.preview) {
        setDraftPreview(res.preview);
      }
      addTurn("assistant", res.reply);
    });
  }

  function handleConfirm() {
    if (!activeDraft || !draftPreview || !agree) return;
    void a.act(async () => {
      const res = await api(`/grievance-drafts/${activeDraft.id}/confirm`, grievance, {
        method: "POST",
        body: { expected_version: draftPreview.draft.version, preview_token: draftPreview.preview_token },
      });
      setRegisteredRef(res.reference);
      addTurn("assistant", tr(`Registered! Reference: ${res.reference}`, `पंजीकृत! संदर्भ: ${res.reference}`, `नोंदणी पूर्ण! संदर्भ: ${res.reference}`));
      onRegistered?.(res.id);
    });
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold text-gov-navy">
          <Bot className="mr-1 inline h-4 w-4" />
          {tr("AI Grievance Assistant", "AI शिकायत सहायक", "AI तक्रार सहाय्यक")}
        </span>
        <select
          aria-label={t("language")}
          className="rounded border border-gov-border px-2 py-1 text-sm"
          value={lang}
          onChange={(e) => setLang(e.target.value as Locale)}
        >
          <option value="en">English</option>
          <option value="hi">हिन्दी</option>
          <option value="mr">मराठी</option>
        </select>
      </div>

      <Notice error={a.error} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("locality") + " · " + t("optional")}>
          <input maxLength={255} value={loc} onChange={(e) => setLoc(e.target.value)} />
        </Field>
        <Field label={t("taluka") + " · " + t("optional")}>
          <input maxLength={255} value={taluka} onChange={(e) => setTaluka(e.target.value)} />
        </Field>
      </div>
      <LocationConsentControl
        onSuggestions={(s) => {
          if (s.locality) setLoc((prev) => (prev.trim() ? prev : s.locality ?? ""));
          const tVal = s.taluka ?? s.district;
          if (tVal) setTaluka((prev) => (prev.trim() ? prev : tVal));
        }}
      />

      <div className="max-h-72 space-y-2 overflow-y-auto rounded-lg border border-gov-border bg-slate-50 p-3">
        {turns.map((turn, idx) => (
          <div
            key={idx}
            className={`max-w-[85%] rounded-lg px-3 py-2 text-sm ${
              turn.role === "citizen"
                ? "ml-auto bg-gov-blue text-white"
                : "mr-auto border border-gov-border bg-white text-gov-navy"
            }`}
          >
            {turn.text}
          </div>
        ))}
      </div>

      {draftPreview && activeDraft && !registeredRef && (
        <div className="space-y-2 rounded-lg border border-gov-blue/30 bg-gov-sky/40 p-3 text-sm">
          <p className="font-semibold text-gov-navy">{tr("Confirm Grievance Summary", "शिकायत सारांश की पुष्टि करें", "तक्रार सारांशाची पुष्टी करा")}</p>
          <p><strong>{t("description")}:</strong> {activeDraft.complaint_text}</p>
          <p><strong>{t("locality")}:</strong> {activeDraft.locality ?? "—"} · <strong>{t("taluka")}:</strong> {activeDraft.taluka ?? "—"}</p>
          <label className="flex items-start gap-2">
            <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
            <span>{t("agree")}</span>
          </label>
          <Button type="button" disabled={!agree || a.pending} onClick={handleConfirm}>
            {t("confirm")}
          </Button>
        </div>
      )}

      {!registeredRef && (
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            handleSend();
          }}
        >
          <input
            className="flex-1 rounded border border-gov-border px-3 py-2 text-sm"
            placeholder={tr("Type your message…", "अपना संदेश लिखें…", "तुमचा संदेश लिहा…")}
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
          <Button type="submit" disabled={a.pending || !input.trim()}>
            <Send size={16} />
            {t("send")}
          </Button>
        </form>
      )}
    </div>
  );
}

export function VoiceAssistantPanel({
  sttConfigured,
  twilioConfigured,
  onUseTranscript,
}: {
  sttConfigured: boolean;
  twilioConfigured: boolean;
  onUseTranscript: (text: string, lang: Locale, locality: string | null, taluka: string | null) => void;
}) {
  const { locale, tr, t } = useLang();
  const [lang, setLang] = useState<Locale>(locale);
  const [consent, setConsent] = useState(false);
  const [listening, setListening] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [transcript, setTranscript] = useState("");
  const [loc, setLoc] = useState("");
  const [taluka, setTaluka] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const srRef = useRef<{ stop?: () => void } | null>(null);
  const srFinalChunksRef = useRef<string[]>([]);
  const userEditedRef = useRef(false);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const a = useAction();

  useEffect(() => {
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current);
      try { srRef.current?.stop?.(); } catch { /* ignore */ }
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  async function startRecording() {
    setStatusMsg("");
    srFinalChunksRef.current = [];
    userEditedRef.current = false;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      chunksRef.current = [];
      rec.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      rec.onstop = () => {
        stream.getTracks().forEach((trck) => trck.stop());
        try { srRef.current?.stop?.(); } catch { /* ignore */ }
        srRef.current = null;
        const blob = new Blob(chunksRef.current, { type: rec.mimeType || "audio/webm" });
        const url = URL.createObjectURL(blob);
        setAudioUrl(url);
        const webSpeechText = srFinalChunksRef.current.join(" ").trim();
        if (sttConfigured && consent) {
          void a.act(async () => {
            const token = session.credentials().token;
            try {
              const res = await fetch(`/api/v1/voice/transcribe?language=${lang}`, {
                method: "POST",
                headers: {
                  ...(token ? { Authorization: `Bearer ${token}` } : {}),
                  "X-Audio-Consent": "explicit",
                  "Content-Type": blob.type || "audio/webm",
                },
                body: blob,
              });
              if (res.ok) {
                const data = await res.json();
                const serverText = typeof data.transcript === "string" ? data.transcript.trim() : "";
                if (serverText) {
                  // Server transcription takes precedence over Web Speech; never concatenate duplicates.
                  if (!userEditedRef.current) setTranscript(serverText);
                  return;
                }
              }
            } catch {
              // Fall back to Web Speech or manual entry below.
            }
            if (webSpeechText) {
              if (!userEditedRef.current) setTranscript(webSpeechText);
            } else {
              setStatusMsg(tr(
                "Transcription unavailable or no speech detected. Please type or edit below.",
                "ट्रांसक्रिप्शन उपलब्ध नहीं है या आवाज़ स्पष्ट नहीं थी। कृपया नीचे टाइप या संपादित करें।",
                "ट्रान्सक्रिप्शन उपलब्ध नाही किंवा आवाज स्पष्ट नव्हता. कृपया खाली टाइप किंवा संपादित करा.",
              ));
            }
          });
        } else if (!webSpeechText && !srRef.current) {
          setStatusMsg(tr(
            "Speech transcription is unavailable. Please type your complaint below.",
            "स्पीच ट्रांसक्रिप्शन उपलब्ध नहीं है। कृपया अपनी शिकायत नीचे लिखें।",
            "स्पीच ट्रान्सक्रिप्शन उपलब्ध नाही. कृपया तुमची तक्रार खाली लिहा.",
          ));
        }
      };
      rec.start();
      recorderRef.current = rec;
      setListening(true);
      setSeconds(0);
      timerRef.current = window.setInterval(() => setSeconds((s) => s + 1), 1000);

      // Also attach browser SpeechRecognition if available for instant live transcript
      const SR = (window as unknown as { SpeechRecognition?: new () => unknown; webkitSpeechRecognition?: new () => unknown }).SpeechRecognition
        || (window as unknown as { webkitSpeechRecognition?: new () => unknown }).webkitSpeechRecognition;
      if (SR) {
        type SRResultItem = { transcript: string };
        type SRResult = ArrayLike<SRResultItem> & { isFinal?: boolean };
        type SREvent = { resultIndex?: number; results: ArrayLike<SRResult> };
        const sr = new SR() as {
          lang: string;
          interimResults: boolean;
          continuous?: boolean;
          onresult: (e: SREvent) => void;
          start: () => void;
          stop?: () => void;
        };
        sr.lang = lang === "hi" ? "hi-IN" : lang === "mr" ? "mr-IN" : "en-IN";
        sr.interimResults = true;
        sr.continuous = true;
        sr.onresult = (e) => {
          const startIdx = typeof e.resultIndex === "number" ? e.resultIndex : 0;
          let updated = false;
          for (let i = startIdx; i < e.results.length; i++) {
            const res = e.results[i];
            if (res.isFinal === false) continue;
            const spoken = res?.[0]?.transcript?.trim();
            if (!spoken) continue;
            const chunks = srFinalChunksRef.current;
            if (chunks[chunks.length - 1] !== spoken) {
              chunks.push(spoken);
              updated = true;
            }
          }
          if (updated && !userEditedRef.current) {
            setTranscript(srFinalChunksRef.current.join(" "));
          }
        };
        srRef.current = sr;
        try { sr.start(); } catch { srRef.current = null; }
      }
    } catch {
      setStatusMsg(tr("Microphone permission denied or unavailable. Use the text box below.", "माइक्रोफ़ोन अनुमति नहीं मिली। नीचे लिखकर शिकायत दर्ज करें।", "मायक्रोफोन परवानगी नाकारली किंवा उपलब्ध नाही. खाली टाइप करा."));
    }
  }

  function stopRecording() {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    try { srRef.current?.stop?.(); } catch { /* ignore */ }
    recorderRef.current?.stop();
    setListening(false);
  }

  function speakPrompt() {
    if (!("speechSynthesis" in window)) return;
    const text = {
      en: "Please describe your grievance clearly, including your locality and taluka.",
      hi: "कृपया अपनी शिकायत स्पष्ट रूप से बताएं, साथ में इलाका और तालुका भी बोलें।",
      mr: "कृपया तुमची तक्रार स्पष्टपणे सांगा, तसेच परिसर आणि तालुकाही सांगा.",
    }[lang];
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
  }

  return (
    <div className="space-y-4">
      <p className="text-xs text-gov-muted">
        {tr(
          `Browser voice recording & transcription (${sttConfigured ? "Groq Whisper + Web Speech" : "Web Speech / text fallback"}). Realtime Twilio telephony: ${twilioConfigured ? "Configured" : "Not configured"}.`,
          `ब्राउज़र वॉइस रिकॉर्डिंग और ट्रांसक्रिप्शन (${sttConfigured ? "Groq Whisper + Web Speech" : "Web Speech / टेक्स्ट फ़ॉलबैक"})। Twilio टेलीफ़ोनी: ${twilioConfigured ? "सक्रिय" : "कॉन्फ़िगर नहीं"}।`,
          `ब्राउझर आवाज रेकॉर्डिंग आणि ट्रान्सक्रिप्शन (${sttConfigured ? "Groq Whisper + Web Speech" : "Web Speech / मजकूर पर्याय"})। Twilio टेलिफोनी: ${twilioConfigured ? "सक्रिय" : "कॉन्फिगर नाही"}।`,
        )}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <select
          aria-label={t("language")}
          className="rounded border border-gov-border px-2 py-1 text-sm"
          value={lang}
          onChange={(e) => setLang(e.target.value as Locale)}
        >
          <option value="en">English</option>
          <option value="hi">हिन्दी</option>
          <option value="mr">मराठी</option>
        </select>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          <span>{tr("I consent to device microphone recording", "मैं माइक्रोफ़ोन रिकॉर्डिंग की सहमति देता हूँ", "मी मायक्रोफोन रेकॉर्डिंगची संमती देतो")}</span>
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {!listening ? (
          <Button type="button" disabled={!consent} onClick={() => void startRecording()}>
            <Mic size={16} />
            {tr("Start recording", "रिकॉर्डिंग शुरू करें", "रेकॉर्डिंग सुरू करा")}
          </Button>
        ) : (
          <Button type="button" variant="secondary" onClick={stopRecording}>
            <Square size={16} />
            {tr(`Stop (${seconds}s)`, `रोकें (${seconds}s)`, `थांबवा (${seconds}s)`)}
          </Button>
        )}
        <Button type="button" variant="secondary" onClick={speakPrompt}>
          <Volume2 size={16} />
          {tr("Speak instructions", "निर्देश सुनें", "सूचना ऐका")}
        </Button>
        {audioUrl && (
          <Button
            type="button"
            variant="quiet"
            onClick={() => {
              URL.revokeObjectURL(audioUrl);
              setAudioUrl(null);
            }}
          >
            <Trash2 size={16} />
            {tr("Discard audio", "ऑडियो हटाएँ", "ऑडिओ काढा")}
          </Button>
        )}
      </div>
      {audioUrl && <audio controls src={audioUrl} className="w-full" />}
      {statusMsg && <p className="text-sm text-amber-700">{statusMsg}</p>}
      <Notice error={a.error} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("locality") + " · " + t("optional")}>
          <input maxLength={255} value={loc} onChange={(e) => setLoc(e.target.value)} />
        </Field>
        <Field label={t("taluka") + " · " + t("optional")}>
          <input maxLength={255} value={taluka} onChange={(e) => setTaluka(e.target.value)} />
        </Field>
      </div>
      <LocationConsentControl
        onSuggestions={(s) => {
          if (s.locality) setLoc((prev) => (prev.trim() ? prev : s.locality ?? ""));
          const tVal = s.taluka ?? s.district;
          if (tVal) setTaluka((prev) => (prev.trim() ? prev : tVal));
        }}
      />
      <Field label={tr("Editable transcript", "संपादन योग्य ट्रांसक्रिप्ट", "संपादनयोग्य मजकूर")}>
        <textarea
          rows={4}
          value={transcript}
          onChange={(e) => {
            userEditedRef.current = true;
            setTranscript(e.target.value);
          }}
          placeholder={tr("Your spoken transcript will appear here (or type directly)…", "आपकी आवाज़ यहाँ लिखी जाएगी (या सीधे लिखें)…", "तुमचा आवाज येथे दिसेल (किंवा थेट टाइप करा)…")}
        />
      </Field>
      <Button
        type="button"
        disabled={!transcript.trim() || a.pending}
        onClick={() => {
          const text = transcript.trim();
          if (!text) return;
          void a.act(async () => {
            const gate = await api("/omnichannel/intent-gate", intentGateSchema, {
              method: "POST",
              body: {
                text,
                channel: "voice",
                preferred_language: lang,
                has_active_draft: false,
              },
            });
            if (!gate.allow_draft_creation) {
              setStatusMsg(gate.reply);
              return;
            }
            onUseTranscript(text, lang, loc.trim() || null, taluka.trim() || null);
          });
        }}
      >
        <Send size={16} />
        {tr("Create reviewable draft from transcript", "ट्रांसक्रिप्ट से मसौदा बनाएँ", "मजकुरातून मसुदा तयार करा")}
      </Button>
    </div>
  );
}

export function EmailIntakePanel({ enabled, mailbox }: { enabled: boolean; mailbox: string | null }) {
  const { tr } = useLang();
  const [copied, setCopied] = useState(false);

  if (!enabled || !mailbox) {
    return (
      <div className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
        <p className="font-semibold">
          <Mail className="mr-1 inline h-4 w-4" />
          {tr("Email intake is currently unavailable", "ईमेल शिकायत सेवा अभी उपलब्ध नहीं है", "ईमेल तक्रार सेवा सध्या उपलब्ध नाही")}
        </p>
        <p>
          {tr(
            "Gmail OAuth is not configured on this backend. An administrator must configure GMAIL_ENABLED=true and Google OAuth credentials in .env.",
            "इस सर्वर पर Gmail OAuth कॉन्फ़िगर नहीं है। एडमिन को .env में GMAIL_ENABLED=true और Google OAuth सेट करना होगा।",
            "या सर्व्हरवर Gmail OAuth कॉन्फिगर केलेले नाही. प्रशासकाने .env मध्ये GMAIL_ENABLED=true आणि Google OAuth सेट करणे आवश्यक आहे.",
          )}
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-3 text-sm">
      <p>
        {tr(
          "Send an ordinary email from your own email app—no Gmail permission required. Replies in the same thread update your draft or dispute.",
          "अपने ईमेल ऐप से सामान्य ईमेल भेजें। उसी थ्रेड में उत्तर देने से मसौदा या विवाद अपडेट होता है।",
          "तुमच्या स्वतःच्या ईमेल अ‍ॅपवरून ईमेल पाठवा. त्याच थ्रेडमध्ये उत्तर दिल्यास मसुदा किंवा वाद अद्ययावत होतो.",
        )}
      </p>
      <div className="flex flex-wrap items-center gap-2 rounded border border-gov-border bg-slate-50 p-3">
        <code className="font-semibold select-all">{mailbox}</code>
        <Button
          type="button"
          variant="secondary"
          onClick={async () => {
            await navigator.clipboard.writeText(mailbox);
            setCopied(true);
          }}
        >
          {copied ? <Check size={15} /> : <Copy size={15} />}
          {copied ? tr("Copied", "कॉपी किया", "कॉपी झाले") : tr("Copy email", "ईमेल कॉपी करें", "ईमेल कॉपी करा")}
        </Button>
        <Button asChild variant="secondary">
          <a href={`mailto:${mailbox}?subject=Samadhan%20AI%20Grievance`}>
            <ExternalLink size={15} />
            {tr("Compose email", "ईमेल लिखें", "ईमेल लिहा")}
          </a>
        </Button>
      </div>
      <ul className="list-disc space-y-1 pl-5 text-gov-muted">
        <li>{tr("Supported attachments: JPEG, PNG, PDF, and audio notes.", "समर्थित अटैचमेंट: JPEG, PNG, PDF और ऑडियो।", "समर्थित संलग्नके: JPEG, PNG, PDF आणि ऑडिओ.")}</li>
        <li>{tr("Include your locality and taluka in the email body.", "ईमेल में अपना इलाका और तालुका लिखें।", "ईमेलमध्ये तुमचा परिसर आणि तालुका लिहा.")}</li>
      </ul>
    </div>
  );
}

const anonSubmitSchema = z.object({
  reference: z.string(),
  tracking_token: z.string(),
  status: z.string(),
  privacy_mode: z.string(),
  notice: z.string(),
});

export function AnonymousIntakePanel() {
  const { locale, tr, t } = useLang();
  const [text, setText] = useState("");
  const [loc, setLoc] = useState("");
  const [taluka, setTaluka] = useState("");
  const [lang, setLang] = useState<Locale>(locale);
  const [receipt, setReceipt] = useState<z.infer<typeof anonSubmitSchema> | null>(null);
  const [copied, setCopied] = useState(false);
  const a = useAction();

  return (
    <div className="space-y-4">
      <p className="text-sm text-gov-muted">
        <Shield className="mr-1 inline h-4 w-4" />
        {tr(
          "Submit without linking your name, phone, or email. Save the generated tracking token—it cannot be recovered if lost.",
          "बिना नाम, फ़ोन या ईमेल जोड़े शिकायत दर्ज करें। मिला हुआ ट्रैकिंग टोकन सुरक्षित रखें।",
          "नाव, फोन किंवा ईमेल न जोडता तक्रार नोंदवा. मिळालेला ट्रॅकिंग टोकन जपून ठेवा.",
        )}
      </p>
      <Notice error={a.error} />
      {receipt ? (
        <div className="space-y-3 rounded-lg border border-emerald-300 bg-emerald-50 p-4 text-sm text-emerald-950">
          <p className="font-semibold">{tr("Anonymous Grievance Submitted", "गुमनाम शिकायत दर्ज हुई", "निनावी तक्रार नोंदवली गेली")}</p>
          <p><strong>{t("reference")}:</strong> <code>{receipt.reference}</code></p>
          <p><strong>{tr("Tracking token", "ट्रैकिंग टोकन", "ट्रॅकिंग टोकन")}:</strong> <code className="select-all">{receipt.tracking_token}</code></p>
          <p className="text-xs">{receipt.notice}</p>
          <Button
            type="button"
            variant="secondary"
            onClick={async () => {
              await navigator.clipboard.writeText(`${receipt.reference} | ${receipt.tracking_token}`);
              setCopied(true);
            }}
          >
            {copied ? <Check size={15} /> : <Copy size={15} />}
            {copied ? tr("Copied", "कॉपी किया", "कॉपी झाले") : tr("Copy reference & token", "संदर्भ व टोकन कॉपी करें", "संदर्भ व टोकन कॉपी करा")}
          </Button>
        </div>
      ) : (
        <form
          className="space-y-3"
          onSubmit={(e) =>
            submit(e, () =>
              void a.act(async () => {
                const res = await api("/privacy/anonymous/submit", anonSubmitSchema, {
                  method: "POST",
                  body: {
                    complaint_text: text.trim(),
                    locality: loc.trim() || null,
                    taluka: taluka.trim() || null,
                    language: lang,
                  },
                });
                setReceipt(res);
              }),
            )
          }
        >
          <Field label={t("description")}>
            <textarea required minLength={5} rows={4} value={text} onChange={(e) => setText(e.target.value)} />
          </Field>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label={t("locality")}><input value={loc} onChange={(e) => setLoc(e.target.value)} /></Field>
            <Field label={t("taluka")}><input value={taluka} onChange={(e) => setTaluka(e.target.value)} /></Field>
            <Field label={t("language")}>
              <select value={lang} onChange={(e) => setLang(e.target.value as Locale)}>
                <option value="en">English</option>
                <option value="hi">हिन्दी</option>
                <option value="mr">मराठी</option>
              </select>
            </Field>
          </div>
          <LocationConsentControl
            onSuggestions={(s) => {
              if (s.locality) setLoc((prev) => (prev.trim() ? prev : s.locality ?? ""));
              const tVal = s.taluka ?? s.district;
              if (tVal) setTaluka((prev) => (prev.trim() ? prev : tVal));
            }}
          />
          <Button type="submit" disabled={a.pending || text.trim().length < 5}>
            <Shield size={16} />
            {tr("Submit anonymously", "गुमनाम रूप से जमा करें", "निनावी नोंदवा")}
          </Button>
        </form>
      )}
    </div>
  );
}

export function DashboardChannelsCard() {
  const { tr } = useLang();
  return (
    <Panel title={tr("Public WhatsApp Channel", "सार्वजनिक WhatsApp माध्यम", "सार्वजनिक WhatsApp माध्यम")}>
      <WhatsAppIntakePanel />
    </Panel>
  );
}

const omnichannelMeSchema = z.object({
  memory: z.object({
    active_draft_id: z.string().nullable(),
    last_channel: z.string(),
    pending_confirmation: z.boolean(),
    last_grievance_ref: z.string().nullable(),
  }),
  active_drafts: z.array(
    z.object({
      id: z.string(),
      version: z.number(),
      state: z.string(),
      language: z.string(),
    }),
  ),
});

export function WhatsAppIntakePanel() {
  const { tr } = useLang();
  const caps = useCapabilities();
  const omni = useQuery({
    queryKey: ["omnichannel-me"],
    queryFn: ({ signal }) => api("/omnichannel/me", omnichannelMeSchema, { signal }),
  });

  const waDraft =
    omni.data?.memory.last_channel === "whatsapp" && omni.data.memory.active_draft_id
      ? omni.data.active_drafts.find((d) => d.id === omni.data?.memory.active_draft_id)
      : null;

  const waEnabled = Boolean(caps.data?.whatsapp.enabled && caps.data.whatsapp.business_number);
  const businessNumber = caps.data?.whatsapp.business_number ?? null;

  return (
    <div className="space-y-4 text-sm">
      <div className="rounded-lg border border-gov-border bg-slate-50 p-4 space-y-2">
        <p className="font-semibold text-gov-navy">
          {tr("Submit via public WhatsApp service number", "सार्वजनिक WhatsApp नंबर से शिकायत दर्ज करें", "सार्वजनिक WhatsApp क्रमांकाद्वारे तक्रार नोंदवा")}
        </p>
        {!caps.isPending && !waEnabled ? (
          <p className="text-amber-700 font-medium">
            {tr(
              "WhatsApp intake is currently unavailable because no public business number is configured.",
              "WhatsApp सेवा अभी उपलब्ध नहीं है क्योंकि सार्वजनिक बिज़नेस नंबर कॉन्फ़िगर नहीं है।",
              "WhatsApp सेवा सध्या उपलब्ध नाही कारण सार्वजनिक बिझनेस क्रमांक कॉन्फिगर केलेला नाही.",
            )}
          </p>
        ) : (
          <>
            <p className="text-gov-muted">
              {tr(
                "Describe your issue directly in WhatsApp, answer follow-up questions, review the grievance summary, and confirm submission in WhatsApp. No grievance is filed until you explicitly confirm.",
                "WhatsApp पर अपनी समस्या लिखें, प्रश्नों के उत्तर दें, सारांश की समीक्षा करें और WhatsApp में पुष्टि करें। आपकी पुष्टि के बिना शिकायत दर्ज नहीं होती।",
                "WhatsApp वर तुमची तक्रार लिहा, प्रश्नांची उत्तरे द्या, सारांश तपासा आणि WhatsApp मध्ये पुष्टी करा. तुम्ही पुष्टी करेपर्यंत तक्रार नोंदवली जात नाही.",
              )}
            </p>
            <p className="text-xs text-gov-muted">
              {tr(
                "Privacy note: WhatsApp exposes your phone number to the system (not anonymous). Use Anonymous intake for unlinked reporting.",
                "गोपनीयता सूचना: WhatsApp आपका फ़ोन नंबर सिस्टम को दिखाता है (गुमनाम नहीं)। गुमनाम रिपोर्टिंग के लिए Anonymous विकल्प चुनें।",
                "गोपनीयता सूचना: WhatsApp तुमचा फोन नंबर सिस्टमला दाखवते (निनावी नाही). निनावी तक्रारीसाठी Anonymous पर्याय वापरा.",
              )}
            </p>
            {businessNumber && (
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <code className="rounded border border-gov-border bg-white px-2 py-1 font-semibold select-all">
                  +{businessNumber}
                </code>
                <Button asChild variant="secondary">
                  <a href={`https://wa.me/${businessNumber}`} target="_blank" rel="noreferrer">
                    <ExternalLink size={15} />
                    {tr("Open WhatsApp chat", "WhatsApp चैट खोलें", "WhatsApp चॅट उघडा")}
                  </a>
                </Button>
              </div>
            )}
          </>
        )}
      </div>

      {waDraft && (
        <div className="rounded-lg border border-gov-blue/30 bg-gov-sky/40 p-4 space-y-2">
          <p className="font-semibold text-gov-navy">
            {tr("WhatsApp-originated draft ready for review", "WhatsApp से प्राप्त मसौदा समीक्षा के लिए तैयार है", "WhatsApp वरून आलेला मसुदा पडताळणीसाठी तयार आहे")}
          </p>
          <p className="text-gov-muted">
            {tr("State", "स्थिति", "स्थिती")}: <strong>{waDraft.state}</strong>
          </p>
          <Button asChild variant="secondary">
            <a href={`/draft/${waDraft.id}`}>
              {tr("Review and confirm draft", "मसौदे की समीक्षा और पुष्टि करें", "मसुदा तपासा आणि पुष्टी करा")}
            </a>
          </Button>
        </div>
      )}
    </div>
  );
}
