import { RecordingDialog } from "./RecordingDialog";
import { Mic, Trash2, Volume2 } from "lucide-react";
import { Button } from "./components/ui/button";
import { monoWav } from "./pcm";
import { api } from "./api";
import { z } from "zod";
import { useEffect, useRef, useState } from "react";
import type { Locale } from "./contracts";

const copy = {
  en: [
    "Voice intake",
    "I agree to record on this device.",
    "Start recording",
    "Stop",
    "Discard",
    "Use the text field below. External transcription is unavailable for this recording.",
    "Microphone unavailable. You can continue by typing.",
    "Read instructions",
    "Mute",
    "A local voice is unavailable.",
    "Recording",
    "Listen to recording",
    "Stop playback",
  ],
  hi: [
    "आवाज़ से शिकायत",
    "मैं इस उपकरण पर रिकॉर्ड करने की सहमति देता हूँ।",
    "रिकॉर्डिंग शुरू करें",
    "रोकें",
    "हटाएँ",
    "नीचे लिखें। इस रिकॉर्डिंग के लिए बाहरी लिप्यंतरण उपलब्ध नहीं है।",
    "माइक्रोफ़ोन उपलब्ध नहीं है। आप लिख सकते हैं।",
    "निर्देश सुनें",
    "मौन करें",
    "स्थानीय आवाज़ उपलब्ध नहीं है।",
    "रिकॉर्डिंग",
    "रिकॉर्डिंग सुनें",
    "सुनना बंद करें",
  ],
  mr: [
    "आवाजाने तक्रार",
    "या उपकरणावर ध्वनिमुद्रण करण्यास माझी संमती आहे.",
    "ध्वनिमुद्रण सुरू करा",
    "थांबवा",
    "काढून टाका",
    "खाली मजकूर लिहा. या ध्वनिमुद्रणासाठी बाह्य लिप्यंतरण उपलब्ध नाही.",
    "मायक्रोफोन उपलब्ध नाही. तुम्ही मजकूर लिहू शकता.",
    "सूचना ऐका",
    "आवाज बंद करा",
    "स्थानिक आवाज उपलब्ध नाही.",
    "ध्वनिमुद्रण",
    "ध्वनिमुद्रण ऐका",
    "ऐकणे थांबवा",
  ],
};
export function Voice({
  language,
  draft,
  onUse,
}: {
  language: Locale;
  draft?: { id: string; version: number; human_review_required: boolean };
  onUse: (text: string) => void;
}) {
  const c = copy[language],
    [consent, setConsent] = useState(false),
    [seconds, setSeconds] = useState(0),
    [state, setState] = useState<"idle" | "waiting" | "recording" | "paused" | "error">(
      "idle",
    ),
    [url, setUrl] = useState(""),
    [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]),
    [muted, setMuted] = useState(false);
  const [eligible, setEligible] = useState(false),
    [file, setFile] = useState<File | null>(null),
    [transcript, setTranscript] = useState(""),
    [upload, setUpload] = useState<"idle" | "busy" | "error">("idle");
  const draftId = draft?.id,
    version = draft?.version;
  useEffect(() => {
    const controller = new AbortController();
    setEligible(false);
    setFile(null);
    setTranscript("");
    setUpload("idle");
    if (draftId)
      void api(
        "/voice/drafts/" + draftId + "/eligibility?version=" + version,
        z.object({ fixture_only: z.boolean() }),
        { signal: controller.signal },
      )
        .then((x) => {
          if (!controller.signal.aborted) setEligible(x.fixture_only);
        })
        .catch(() => {});
    return () => controller.abort();
  }, [draftId, version, language]);
  const epoch = useRef(0),
    pending = useRef<AbortController | null>(null),
    fileInput = useRef<HTMLInputElement | null>(null),
    recorder = useRef<MediaRecorder | null>(null),
    track = useRef<MediaStream | null>(null),
    timer = useRef<ReturnType<typeof setInterval> | undefined>(undefined),
    clip = useRef(""),
    recorded = useRef<Blob | null>(null);
  const [localText, setLocalText] = useState("");
  const [activeStream, setActiveStream] = useState<MediaStream | null>(null);
  const timing = useRef({ began: 0, elapsed: 0 });
  function togglePause() {
    const r = recorder.current;
    if (!r) return;
    const clock = timing.current;
    if (r.state === "recording") {
      r.pause();
      clock.elapsed += performance.now() - clock.began;
      setState("paused");
    } else if (r.state === "paused") {
      r.resume();
      clock.began = performance.now();
      setState("recording");
    }
  }
  function discard() {
    epoch.current++;
    pending.current?.abort();
    pending.current = null;
    if (fileInput.current) fileInput.current.value = "";
    setFile(null);
    clearInterval(timer.current);
    if (recorder.current && recorder.current.state !== "inactive") recorder.current.stop();
    setActiveStream(null);
    track.current?.getTracks().forEach((t) => t.stop());
    recorder.current = null;
    track.current = null;
    if (clip.current) URL.revokeObjectURL(clip.current);
    clip.current = "";
    recorded.current = null;
    setLocalText("");
    setUrl("");
    setTranscript("");
    setUpload("idle");
    setState("idle");
    setSeconds(0);
  }
  useEffect(() => {
    const synth = window.speechSynthesis;
    function update() {
      setVoices(synth?.getVoices().filter((v) => v.localService) ?? []);
    }
    update();
    synth?.addEventListener("voiceschanged", update);
    return () => {
      synth?.removeEventListener("voiceschanged", update);
      synth?.cancel();
      discard();
    };
  }, [language, draftId, version]);
  async function start() {
    discard();
    if (!consent) return;
    const current = epoch.current;
    setState("waiting");
    try {
      if (!window.MediaRecorder || !navigator.mediaDevices?.getUserMedia)
        throw Error();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (current !== epoch.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      track.current = stream;
      const r = new MediaRecorder(stream);
      recorder.current = r;
      let bytes = 0;
      const chunks: BlobPart[] = [];
      r.ondataavailable = (e) => {
        if (current !== epoch.current) return;
        bytes += e.data.size;
        if (bytes > 3000000) {
          discard();
          setState("error");
          return;
        }
        chunks.push(e.data);
      };
      r.onerror = () => {
        if (current === epoch.current) {
          discard();
          setState("error");
        }
      };
      r.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        if (current !== epoch.current) return;
        recorder.current = null;
        track.current = null;
        clearInterval(timer.current);
        recorded.current = new Blob(chunks, { type: r.mimeType });
        clip.current = URL.createObjectURL(recorded.current);
        setActiveStream(null);
        setUrl(clip.current);
        setState("idle");
      };
      r.start(250);
      setState("recording");
      setActiveStream(stream);
      const clock = timing.current = { began: performance.now(), elapsed: 0 };
      timer.current = setInterval(() => {
        if (r.state !== "recording") return;
        const n = Math.floor((clock.elapsed + performance.now() - clock.began) / 1000);
        setSeconds(n);
        if (n >= 30 && r.state === "recording") r.stop();
      }, 250);
    } catch {
      if (current === epoch.current) {
        discard();
        setState("error");
      }
    }
  }
  const voice = voices.find((v) => v.lang.split(/[-_]/)[0] === language);
  return (
    <fieldset className="voice-input">
      <legend className="sr-only">{c[0]}</legend>
      <label>
        <input
          type="checkbox"
          checked={consent}
          onChange={(e) => {
            setConsent(e.target.checked);
            if (!e.target.checked) discard();
          }}
        />
        {c[1]}
      </label>
      <div className="voice-actions">
        <Button type="button" disabled={!consent || state === "waiting" || !!activeStream}
          onClick={() => void start()}>
          <Mic size={16}/>{c[2]}
        </Button>
        {(url || state === "waiting") && <Button variant="secondary" type="button" onClick={discard}>
          <Trash2 size={15}/>{c[4]}
        </Button>}
      </div>
      {activeStream && <RecordingDialog language={language} stream={activeStream} paused={state === "paused"}
        seconds={seconds} toggle={togglePause} discard={discard} copy={c}
        stop={() => { if (recorder.current && recorder.current.state !== "inactive") recorder.current.stop(); }}
      />}
      <p role="status">
        {state === "error" ? c[6] : state === "waiting"
          ? {en:"Waiting for microphone permission…",hi:"माइक्रोफ़ोन की अनुमति की प्रतीक्षा…",mr:"माइकच्या परवानगीची प्रतीक्षा…"}[language]
          : !activeStream && c[5]}
      </p>
      {url && <audio controls src={url} aria-label={c[11]} />}
      {url && import.meta.env.VITE_LOCAL_DICTATION === "true" && !draft?.human_review_required && (
        <div>
          <button type="button" disabled={!consent || upload === "busy"} onClick={async () => {
            if (!consent || !recorded.current) return;
            const current = epoch.current;
            const controller = new AbortController();
            pending.current = controller;
            setUpload("busy"); setLocalText("");
            try {
              const wav = await monoWav(recorded.current);
              if (current !== epoch.current) return;
              const query = new URLSearchParams({language});
              if (draft) {query.set("draft",draft.id); query.set("version",String(draft.version));}
              const reply = await api("/voice/local-dictation?" + query, z.object({
                transcript:z.string().min(1).max(2000),source:z.literal("windows_offline")
              }), {method:"POST",approvedAudio:wav,signal:controller.signal});
              if (current === epoch.current) {setLocalText(reply.transcript); setUpload("idle");}
            } catch {
              if (current === epoch.current) setUpload("error");
            } finally { if (pending.current === controller) pending.current=null; }
          }}>{ {en:"Transcribe one phrase on this computer",hi:"इस कंप्यूटर पर लिप्यंतरण",mr:"या संगणकावर लिप्यंतरण"}[language] }</button>
          {upload==="busy" && <p role="status">…</p>}
          {upload==="error" && <p role="alert">{{en:"Local recognition unavailable for this recording or language. Continue by typing.",hi:"स्थानीय पहचान उपलब्ध नहीं है। लिखकर जारी रखें।",mr:"स्थानिक ओळख उपलब्ध नाही. मजकूर लिहा."}[language]}</p>}
          {localText && <label>{{en:"Review local transcript",hi:"प्रतिलेख की जाँच करें",mr:"प्रतिलेख तपासा"}[language]}
            <textarea value={localText} maxLength={2000} onChange={e=>setLocalText(e.target.value)}/>
            <button type="button" onClick={()=>{onUse(localText);discard();}}>{{en:"Use reviewed transcript",hi:"समीक्षित पाठ चुनें",mr:"तपासलेला मजकूर वापरा"}[language]}</button>
          </label>}
        </div>
      )}
      {eligible && draft && !draft.human_review_required && (
        <div>
          <label>
            {
              {
                en: "Approved fictional WAV",
                hi: "अनुमोदित काल्पनिक WAV",
                mr: "मान्यताप्राप्त काल्पनिक WAV",
              }[language]
            }
            <input
              type="file"
              ref={fileInput}
              accept="audio/wav"
              disabled={upload === "busy"}
              onChange={(e) => {
                setTranscript("");
                setFile(e.target.files?.[0] ?? null);
              }}
            />
          </label>
          <Button variant="secondary"
            type="button"
            disabled={
              !file || file.size > 2880044 || !consent || upload === "busy"
            }
            onClick={async () => {
              if (!file || !consent) return;
              const current = epoch.current;
              const controller = new AbortController();
              pending.current = controller;
              setUpload("busy");
              setTranscript("");
              try {
                const reply = await api(
                  "/voice/drafts/" +
                    draft.id +
                    "/transcript?version=" +
                    draft.version +
                    "&language=" +
                    language,
                  z.object({
                    transcript: z.string().min(1).max(2000),
                    source: z.literal("fictional_transport"),
                  }),
                  { method: "POST", approvedAudio: file, signal: controller.signal },
                );
                if (current === epoch.current) {
                  setTranscript(reply.transcript);
                  setUpload("idle");
                }
              } catch {
                if (current === epoch.current) setUpload("error");
              } finally {
                if (pending.current === controller) pending.current = null;
              }
            }}
          >
            {
              {
                en: "Consent and transcribe fixture",
                hi: "सहमति देकर लिप्यंतरण करें",
                mr: "संमती देऊन लिप्यंतरण करा",
              }[language]
            }
          </Button>
          {upload === "busy" && (
            <p role="status" aria-busy="true">
              …
            </p>
          )}
          {file && file.size > 2880044 && (
            <p role="alert">
              {{
                en: "File too large. Choose a WAV up to 2,880,044 bytes.",
                hi: "फ़ाइल बहुत बड़ी है। 2,880,044 बाइट तक की WAV चुनें।",
                mr: "फाइल खूप मोठी आहे. 2,880,044 बाइटपर्यंतची WAV निवडा.",
              }[language]}
            </p>
          )}
          {upload === "error" && <p role="alert">{c[5]}</p>}
          {transcript && (
            <label>
              {
                {
                  en: "Review fictional transcript",
                  hi: "काल्पनिक प्रतिलेख देखें",
                  mr: "काल्पनिक प्रतिलेख तपासा",
                }[language]
              }
              <textarea
                value={transcript}
                maxLength={2000}
                onChange={(e) => setTranscript(e.target.value)}
              />
              <Button variant="secondary"
                type="button"
                onClick={() => {
                  onUse(transcript);
                  setTranscript("");
                }}
              >
                {
                  {
                    en: "Use edited text",
                    hi: "संपादित पाठ उपयोग करें",
                    mr: "संपादित मजकूर वापरा",
                  }[language]
                }
              </Button>
            </label>
          )}
        </div>
      )}
      <div className="voice-playback">
      <Button variant="quiet"
        type="button"
        disabled={!voice || muted}
        onClick={() => {
          if (!voice?.localService) return;
          const speech = new SpeechSynthesisUtterance(c[5]);
          speech.voice = voice;
          speech.lang = voice.lang;
          window.speechSynthesis.cancel();
          window.speechSynthesis.speak(speech);
        }}
      >
        <Volume2 size={15}/>{c[7]}
      </Button>
      {voice && <><Button variant="quiet" type="button" disabled={!voice} onClick={() => window.speechSynthesis?.cancel()}>
        {c[12]}
      </Button>
      <Button variant="secondary"
        type="button"
        aria-pressed={muted}
        onClick={() => {
          window.speechSynthesis?.cancel();
          setMuted(!muted);
        }}
      >
        {c[8]}
      </Button>
      </>}
      {!voice && <small>{c[9]}</small>}
      </div>
    </fieldset>
  );
}
