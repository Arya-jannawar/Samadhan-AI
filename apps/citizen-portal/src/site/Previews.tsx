import { useState } from "react";
import {
  Check,
  Mic,
  MessageCircle,
  AudioLines,
  Landmark,
  ShieldCheck,
  Clock3,
  GitMerge,
  Search,
  ArrowRight,
  FileText,
  Sparkles,
  Activity,
  Pause,
  Play,
  RotateCcw,
  ChevronRight,
  Users,
  ClipboardList,
  TriangleAlert,
} from "lucide-react";
import { useLang } from "../i18n";
import { categories } from "./categories";

export function Mark() {
  return (
    <svg
      width="32"
      height="32"
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
    >
      <path
        fill="currentColor"
        d="M4 16a14 14 0 1 1 7 12l-8 3 2.6-8A14 14 0 0 1 4 16Z"
      />
      <path
        d="m11 17 5 5 9-10"
        stroke="white"
        strokeWidth="3.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle
        cx="30"
        cy="6"
        r="4.5"
        fill="#71b5ff"
        stroke="white"
        strokeWidth="2"
      />
    </svg>
  );
}
export function Demo() {
  const { tr } = useLang();
  return (
    <span className="demo-label">
      {tr("Illustrative demo", "काल्पनिक डेमो", "नमुना प्रात्यक्षिक")}
    </span>
  );
}
const samples = [
  [
    "en",
    "No water in our area for three days.",
    "Which village and district?",
    "Tamsa, Nanded",
  ],
  [
    "hi",
    "तीन दिन से हमारे इलाके में पानी नहीं आया है।",
    "गाँव और ज़िला बताएँ।",
    "तामसा, नांदेड़",
  ],
  [
    "mr",
    "आमच्या भागात गेल्या तीन दिवसांपासून पाणी येत नाही.",
    "कृपया गाव आणि जिल्हा सांगा.",
    "तामसा, नांदेड",
  ],
] as const;
function LangTabs({
  value,
  change,
}: {
  value: number;
  change: (n: number) => void;
}) {
  return (
    <div className="seg">
      {["EN", "हिंदी", "मराठी"].map((x, i) => (
        <button
          key={x}
          lang={samples[i][0]}
          aria-pressed={i === value}
          onClick={() => change(i)}
        >
          {x}
        </button>
      ))}
    </div>
  );
}
export function Preview() {
  const { tr } = useLang();
  const [index, set] = useState(2),
    [step, go] = useState(2);
  const [lang, message, reply, place] = samples[index];
  const details = [
    [
      tr("Category", "श्रेणी", "श्रेणी"),
      tr("Water Supply", "जल आपूर्ति", "पाणीपुरवठा"),
    ],
    [tr("Location", "स्थान", "ठिकाण"), step ? "Tamsa, Nanded" : "—"],
    [tr("Priority", "प्राथमिकता", "प्राधान्य"), tr("Medium", "मध्यम", "मध्यम")],
    [
      tr("Department", "विभाग", "विभाग"),
      step === 2
        ? tr("Water Supply Department", "जल आपूर्ति विभाग", "पाणीपुरवठा विभाग")
        : "—",
    ],
    ["SLA", step === 2 ? tr("5 days", "5 दिन", "५ दिवस") : "—"],
    [
      tr("Status", "स्थिति", "स्थिती"),
      step === 2
        ? tr("Assigned", "सौंपा गया", "सोपवले")
        : tr("Draft", "मसौदा", "मसुदा"),
    ],
  ];
  return (
    <div className="product-shot">
      <div className="shot-bar">
        <b>
          <Mark /> Samadhan AI
        </b>
        <Demo />
      </div>
      <div className="shot-body">
        <div className="conversation">
          <div className="between">
            <b>
              <MessageCircle />
              {tr("Citizen chat", "नागरिक संवाद", "नागरिक संवाद")}
            </b>
            <LangTabs value={index} change={set} />
          </div>
          <div key={lang} lang={lang} className="exchange">
            <p>{message}</p>
            <p>
              <Mark />
              {reply}
            </p>
            {step > 0 && <p>{place}</p>}
          </div>
        </div>
        <div className="transfer">
          <Sparkles />
        </div>
        <div className="ticket">
          <b>
            <ClipboardList />
            {tr("Grievance details", "शिकायत विवरण", "तक्रार तपशील")}
            <code>#SAM-0248</code>
          </b>
          <dl>
            {details.map(([key, val]) => (
              <div key={key}>
                <dt>{key}</dt>
                <dd>{val}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
      <div className="shot-bar">
        <button className="inline-action" onClick={() => go((step + 1) % 3)}>
          {step === 2 ? <RotateCcw /> : <Play />}
          {
            [
              tr("Add location", "स्थान जोड़ें", "ठिकाण जोडा"),
              tr("Assign department", "विभाग चुनें", "विभाग निवडा"),
              tr("Replay demo", "फिर देखें", "पुन्हा पहा"),
            ][step]
          }
        </button>
        {step === 2 && (
          <strong className="notice-pop" role="status">
            <Check />
            {tr(
              "Grievance successfully registered",
              "शिकायत सफलतापूर्वक दर्ज हुई",
              "तक्रार नोंदवली गेली",
            )}
          </strong>
        )}
      </div>
    </div>
  );
}
function Chat() {
  const [i, set] = useState(0);
  const { tr } = useLang();
  return (
    <div className="mini-chat">
      <LangTabs value={i} change={set} />
      <div key={i} className="exchange" lang={samples[i][0]}>
        <p>{samples[i][1]}</p>
        <p>
          <Mark />
          {samples[i][2]}
          <i className="typing">•••</i>
        </p>
      </div>
      <code>
        {tr("Water supply · 3 days", "जल आपूर्ति · ३ दिन", "पाणीपुरवठा · ३ दिवस")}
      </code>
    </div>
  );
}
function Wave({ still = false }: { still?: boolean }) {
  return (
    <div className={"wave " + (still ? "still" : "")} aria-hidden="true">
      {Array.from({ length: 39 }, (_, i) => (
        <i
          key={i}
          style={{
            height: 6 + 22 * Math.sin(i * 3.8) ** 4,
            animationDelay: -i * 0.17 + "s",
          }}
        />
      ))}
    </div>
  );
}
export function Process() {
  const { tr } = useLang();
  const steps = [
    [
      tr("Describe your issue", "समस्या बताएँ", "समस्या सांगा"),
      tr(
        "Speak or type in English, Hindi or Marathi.",
        "अंग्रेज़ी, हिंदी या मराठी में बोलें या लिखें।",
        "इंग्रजी, हिंदी किंवा मराठीत बोला किंवा लिहा.",
      ),
      <div className="row">
        <Mic />
        <Wave />
      </div>,
    ],
    [
      tr("AI understands", "AI समझता है", "AI समजून घेते"),
      tr(
        "The assistant asks for missing details and suggests a category.",
        "सहायक जानकारी माँगता है और श्रेणी सुझाता है।",
        "सहाय्यक तपशील विचारतो आणि श्रेणी सुचवतो.",
      ),
      <div className="mini-stack">
        <b>
          <Sparkles />
          {tr("Water supply", "जल आपूर्ति", "पाणीपुरवठा")}
        </b>
        <code>Tamsa · Nanded</code>
      </div>,
    ],
    [
      tr(
        "Reach the right department",
        "सही विभाग तक पहुँचें",
        "योग्य विभागापर्यंत पोहोचा",
      ),
      tr(
        "Review your draft. After confirmation, the system checks and routes it.",
        "मसौदा जाँचें। पुष्टि के बाद शिकायत सही विभाग में जाती है।",
        "मसुदा तपासा. पुष्टीनंतर तक्रार योग्य विभागाकडे जाते.",
      ),
      <div className="row">
        <FileText />
        <span className="wire" />
        <Landmark />
      </div>,
    ],
    [
      tr("Track your resolution", "प्रगति देखें", "प्रगती पाहा"),
      tr(
        "Use your tracking ID to follow updates and give feedback.",
        "ट्रैकिंग आईडी से स्थिति देखें और प्रतिक्रिया दें।",
        "ट्रॅकिंग क्रमांकाने स्थिती पाहा आणि अभिप्राय द्या.",
      ),
      <div className="mini-stack">
        <code>#SAM-0248</code>
        <b className="green">
          <Check />
          {tr("Resolved", "समाधान हुआ", "निराकरण झाले")}
        </b>
      </div>,
    ],
  ] as const;
  return (
    <ol className="steps">
      {steps.map(([title, body, art], i) => (
        <li key={title}>
          <span>0{i + 1}</span>
          <div className="diagram">{art}</div>
          <h3>{title}</h3>
          <p>{body}</p>
        </li>
      ))}
    </ol>
  );
}
function Chart() {
  return (
    <svg className="plot" viewBox="0 0 300 72" aria-hidden="true">
      <path
        d="M0 15H300 M0 38H300 M0 61H300"
        stroke="currentColor"
        opacity=".15"
        strokeDasharray="3 4"
      />
      <path
        d="M0 62L23 56 44 59 65 39 88 44 102 30 131 50 154 40 175 44 201 16 224 25 245 10 265 23 294 6"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.5"
      />
    </svg>
  );
}
export function Features() {
  const { tr } = useLang();
  const cards = [
    [
      tr("Multilingual AI assistant", "बहुभाषी AI सहायक", "बहुभाषिक AI सहाय्यक"),
      tr(
        "Switch languages to see how the assistant identifies the issue and its duration.",
        "भाषा बदलकर देखें कि सहायक समस्या और अवधि कैसे पहचानता है।",
        "भाषा बदलून समस्या आणि कालावधी कसा ओळखला जातो ते पाहा.",
      ),
      <Chat />,
    ],
    [
      tr(
        "Intelligent department routing",
        "सही विभाग का चयन",
        "योग्य विभागाची निवड",
      ),
      tr(
        "A reported leak becomes a water department case.",
        "रिसाव की शिकायत जल विभाग तक जाती है।",
        "गळतीची तक्रार पाणी विभागाकडे जाते.",
      ),
      <div className="row">
        <FileText />
        <span className="wire" />
        <Sparkles />
        <span className="wire" />
        <b>
          <Landmark />
          {tr("Water", "जल", "पाणी")}
        </b>
      </div>,
    ],
    [
      tr(
        "Historical intelligence",
        "पुराने मामलों से सीख",
        "जुन्या प्रकरणांतून मार्गदर्शन",
      ),
      tr(
        "Similar repairs suggest checking the supply valve first.",
        "पुरानी मरम्मत के आधार पर पहले वाल्व जाँचें।",
        "जुन्या दुरुस्तीच्या नोंदीनुसार आधी झडप तपासा.",
      ),
      <div className="mini-stack">
        {["042 · 94%", "067 · 82%"].map((x) => (
          <b key={x}>
            <Search /> SAM-{x}
            <meter min="0" max="100" value={Number(x.slice(6, 8))} />
          </b>
        ))}
      </div>,
    ],
    [
      tr("Duplicate detection", "दोहराव की पहचान", "समान तक्रारी ओळखणे"),
      tr(
        "Each report keeps its own tracking ID.",
        "हर शिकायत की अपनी ट्रैकिंग आईडी रहती है।",
        "प्रत्येक तक्रारीचा क्रमांक स्वतंत्र राहतो.",
      ),
      <div className="mini-stack">
        <b>
          <Users />
          <span className="wire" />
          <GitMerge />
        </b>
        {tr(
          "5 complaints → 1 shared incident",
          "५ शिकायतें → १ घटना",
          "५ तक्रारी → १ घटना",
        )}
      </div>,
    ],
    [
      tr("Predictive SLA monitoring", "समय सीमा की निगरानी", "मुदतीचे निरीक्षण"),
      tr(
        "Potential delay detected. Recommended action — officer review.",
        "देरी की आशंका। अधिकारी की समीक्षा सुझाई गई।",
        "विलंबाची शक्यता. अधिकाऱ्यांनी तपासावे.",
      ),
      <div className="mini-stack">
        <Chart />
        <b className="amber">
          <TriangleAlert />
          {tr("18 hours left", "१८ घंटे शेष", "१८ तास शिल्लक")}
        </b>
      </div>,
    ],
    [
      tr("Responsible AI", "ज़िम्मेदार AI", "जबाबदार AI"),
      tr(
        "Sensitive cases wait for authorized human review.",
        "संवेदनशील मामलों की जाँच अधिकृत अधिकारी करते हैं।",
        "संवेदनशील प्रकरणे अधिकृत अधिकारी तपासतात.",
      ),
      <div className="mini-stack">
        <b>
          <ShieldCheck />
          {tr(
            "Policy gate · Private",
            "नीति जाँच · निजी",
            "धोरण तपासणी · खाजगी",
          )}
        </b>
        <b>
          <Clock3 />
          {tr("Pending approval", "स्वीकृति बाकी", "मंजुरी प्रलंबित")}
        </b>
      </div>,
    ],
  ] as const;
  return (
    <div className="bento">
      {cards.map(([title, body, art]) => (
        <article key={title}>
          <h3>{title}</h3>
          <p>{body}</p>
          <div className="diagram">{art}</div>
        </article>
      ))}
    </div>
  );
}
function VoiceDemo() {
  const { tr } = useLang();
  const [play, set] = useState(false),
    [i, change] = useState(2);
  return (
    <div className="voice-demo">
      <LangTabs value={i} change={change} />
      <button
        className={"orb " + (play ? "playing" : "")}
        aria-pressed={play}
        aria-label={tr("Voice animation", "आवाज़ का डेमो", "आवाजाचे प्रात्यक्षिक")}
        onClick={() => set(!play)}
      >
        {play ? <Pause /> : <Mic />}
      </button>
      <Wave still={!play} />
      <span lang={samples[i][0]}>{samples[i][1]}</span>
    </div>
  );
}
export function Channels({ lab }: { lab: boolean }) {
  const { tr } = useLang();
  const items = [
    [
      tr("Web AI chat", "वेब AI चैट", "वेब AI चॅट"),
      tr(
        "Describe the problem naturally and let the assistant guide you.",
        "समस्या बताएँ और सहायक का मार्गदर्शन लें।",
        "समस्या सांगा आणि सहाय्यकाचे मार्गदर्शन घ्या.",
      ),
      <Chat />,
      "/intake",
      tr("Start a conversation", "बातचीत शुरू करें", "संवाद सुरू करा"),
    ],
    [
      tr("AI voice assistant", "AI वॉइस सहायक", "AI आवाज सहाय्यक"),
      tr(
        "Speak instead of typing. This preview never uses your microphone.",
        "बोलकर बताएँ। इस डेमो में माइक इस्तेमाल नहीं होता।",
        "बोलून सांगा. या नमुन्यात माइक वापरला जात नाही.",
      ),
      <VoiceDemo />,
      lab ? "/citizen/voice" : "#voice-example",
      tr("Try voice assistant", "आवाज़ से आज़माएँ", "आवाज वापरा"),
    ],
    [
      "WhatsApp",
      tr(
        "Explore a simulated report and tracking message. No messages are sent.",
        "शिकायत और ट्रैकिंग का नमूना देखें। संदेश नहीं भेजे जाते।",
        "तक्रार आणि मागोव्याचा नमुना पाहा. संदेश पाठवले जात नाहीत.",
      ),
      <div className="phone">
        <b>
          <MessageCircle />
          Samadhan AI
        </b>
        <p>
          {tr("Water outage in Tamsa", "तामसा में पानी बंद", "तामसात पाणी बंद")}
        </p>
        <p>{tr("Registered", "दर्ज हुआ", "नोंद झाली")} · SAM-0248 ✓</p>
      </div>,
      lab ? "/whatsapp-sandbox" : "#message-example",
      tr("Explore WhatsApp", "WhatsApp देखें", "WhatsApp पाहा"),
    ],
  ] as const;
  return (
    <div className="channels">
      {items.map(([title, body, art, to, cta], i) => (
        <article key={title}>
          <div className="diagram">{art}</div>
          <h3>{title}</h3>
          <p>{body}</p>
          {i > 0 && (
            <small>
              {lab
                ? i === 2
                  ? "Sandbox"
                  : tr("Local demo", "स्थानीय डेमो", "स्थानिक नमुना")
                : tr("Preview only", "केवल नमूना", "केवळ नमुना")}
            </small>
          )}
          {lab || !i ? (
            <a href={to}>
              {cta}
              <ArrowRight />
            </a>
          ) : (
            <details id={to.slice(1)}>
              <summary>{cta}</summary>
              {i === 1
                ? tr(
                    "Choose a language and tap the orb to play a simulated waveform. Dictation requires the local lab.",
                    "भाषा चुनें और गोले पर टैप करें। बोलकर दर्ज करना स्थानीय डेमो में उपलब्ध है।",
                    "भाषा निवडा व गोलावर टॅप करा. ध्वनी नोंद स्थानिक नमुन्यात उपलब्ध आहे.",
                  )
                : tr(
                    "If WhatsApp is enabled, link your number in Settings to save drafts.",
                    "WhatsApp उपलब्ध होने पर मसौदे सहेजने के लिए सेटिंग्स में अपना नंबर जोड़ें।",
                    "WhatsApp उपलब्ध असल्यास मसुदे जतन करण्यासाठी सेटिंग्जमध्ये तुमचा क्रमांक जोडा.",
                  )}
            </details>
          )}
        </article>
      ))}
    </div>
  );
}
export function Categories() {
  const { tr } = useLang();
  return (
    <div className="topics">
      {categories.map(([id, Icon, en, hi, mr]) => (
        <a key={id} href={"/intake?category=" + id}>
          <Icon />
          {tr(en, hi, mr)}
          <ChevronRight />
        </a>
      ))}
    </div>
  );
}
export function Officer() {
  const { tr } = useLang();
  return (
    <div className="officer-demo">
      <div className="shot-bar">
        <b>
          <Mark />
          {tr("Officer workspace", "अधिकारी कार्यक्षेत्र", "अधिकारी कार्यक्षेत्र")}
        </b>
        <Demo />
      </div>
      <div className="numbers">
        {[
          [tr("Total grievances", "कुल शिकायतें", "एकूण तक्रारी"), "1,284"],
          [tr("Active", "सक्रिय", "सक्रिय"), "216"],
          [tr("SLA compliance", "समय पर समाधान", "मुदतीत निराकरण"), "94.2%"],
          [tr("High risk", "उच्च जोखिम", "उच्च धोका"), "12"],
        ].map(([a, b]) => (
          <div key={a}>
            {a}
            <strong>{b}</strong>
          </div>
        ))}
      </div>
      <div className="office-grid">
        <div>
          <b>
            <Activity />
            {tr("Department workload", "विभाग का कार्यभार", "विभागाचा कार्यभार")}
          </b>
          <Chart />
          <small>
            {tr(
              "Water supply · Last 7 days",
              "जल आपूर्ति · पिछले ७ दिन",
              "पाणीपुरवठा · मागील ७ दिवस",
            )}
          </small>
        </div>
        <div>
          <b>
            <Users />
            {tr("Human review queue", "मानव समीक्षा", "मानवी तपासणी")}
          </b>
          <div className="between">
            <code>SAM-0248</code>
            {tr("Due in 18h", "१८ घंटे शेष", "१८ तास शिल्लक")}
          </div>
          <div className="between">
            <code>SAM-0312</code>
            {tr("Due in 2 days", "२ दिन शेष", "२ दिवस शिल्लक")}
          </div>
          <b>
            <GitMerge />
            {tr("Duplicate groups", "समान समूह", "समान गट")} · 8
          </b>
        </div>
      </div>
      <div className="shot-bar">
        <b>
          <AudioLines />
          {tr("Recent AI activity", "हाल की AI गतिविधि", "अलीकडील AI कृती")}
        </b>
        {tr(
          "Leak report linked to incident 04",
          "रिसाव की शिकायत घटना ०४ से जुड़ी",
          "गळतीची तक्रार घटना ०४ शी जोडली",
        )}
      </div>
    </div>
  );
}
