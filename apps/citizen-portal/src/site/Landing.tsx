import { useEffect, useState, useRef, type ReactNode } from "react";
import { LazyMotion, MotionConfig, m } from "framer-motion";
import {
  ArrowRight,
  Menu,
  Moon,
  Sun,
  X,
  Check,
  ShieldCheck,
  Eye,
  Fingerprint,
  ScrollText,
  Globe2,
} from "lucide-react";
import { useLang } from "../i18n";
import { Button } from "../components/ui/button";
import {
  initTheme,
  isDarkTheme,
  setDarkTheme,
} from "../../../../packages/ui/theme";
import {
  Preview,
  Demo,
  Process,
  Features,
  Channels,
  Categories,
  Officer,
  Mark,
} from "./Previews";
import { Challenge, Questions, Workflow } from "./Guide";
import "./site.css";

const animations = () => import("./motion").then((mod) => mod.default);

function Brand() {
  return (
    <a className="wordmark" href="#top">
      <Mark />
      Samadhan AI
    </a>
  );
}
function Language({ footer = false }: { footer?: boolean }) {
  const { locale, setLocale, t, tr } = useLang();
  return (
    <label className="locale">
      <Globe2 />
      <select
        aria-label={
          footer
            ? tr("Footer language", "पादलेख की भाषा", "तळटीप भाषा")
            : t("language")
        }
        value={locale}
        onChange={(e) => setLocale(e.target.value as typeof locale)}
      >
        <option value="en">EN</option>
        <option value="hi">हिंदी</option>
        <option value="mr">मराठी</option>
      </select>
    </label>
  );
}
function Block({
  id,
  title,
  label,
  children,
  band = "",
  demo = false,
}: {
  id: string;
  title: string;
  label?: string;
  children: ReactNode;
  band?: string;
  demo?: boolean;
}) {
  return (
    <section className={"block-site " + band} id={id}>
      <m.div
        className="bound"
        initial={false}
        {...(typeof IntersectionObserver === "function"
          ? {
              whileInView: { y: [10, 0] },
              transition: { duration: 0.38 },
              viewport: { once: true, amount: 0.05 },
              onViewportEnter: (entry: IntersectionObserverEntry | null) =>
                entry?.target.classList.add("seen"),
            }
          : {})}
      >
        {label && <small>{label}</small>}
        <h2>{title}</h2>
        {demo && <Demo />}
        {children}
      </m.div>
    </section>
  );
}
function officerUrl() {
  const { hostname, port, protocol } = window.location;
  if (["localhost", "127.0.0.1"].includes(hostname))
    return (
      protocol +
      "//" +
      hostname +
      ":" +
      ({ "5193": 5194, "5293": 5294 }[port] ?? 5174)
    );
  return "/officer/";
}
export function Landing({
  lab = false,
  navigate,
  signedIn = false,
  officer,
}: {
  lab?: boolean;
  navigate?: (url: string) => void;
  signedIn?: boolean;
  officer?: string;
}) {
  const { t, tr } = useLang();
  const [open, toggle] = useState(false),
    [dark, theme] = useState(false),
    [info, show] = useState(0);
  const menu = useRef<HTMLButtonElement>(null),
    dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    initTheme();
    theme(isDarkTheme());
    if (location.hash)
      document.getElementById(location.hash.slice(1))?.scrollIntoView();
  }, []);
  useEffect(() => {
    if (open) document.querySelector<HTMLElement>("#site-nav a")?.focus();
  }, [open]);
  const nav = [
    [tr("How It Works", "प्रक्रिया", "प्रक्रिया"), "#how"],
    [tr("Features", "विशेषताएँ", "वैशिष्ट्ये"), "#features"],
    [tr("Departments", "विभाग", "विभाग"), "#departments"],
    [tr("About", "परिचय", "परिचय"), "#about"],
  ];
  const login = signedIn ? t("dashboard") : tr("Sign In", "साइन इन", "साइन इन");
  const get = tr("Get Started", "शुरू करें", "सुरू करा");
  const [officerPath, setOfficerPath] = useState(officer || "/officer/");
  useEffect(() => {
    if (!officer) setOfficerPath(officerUrl());
  }, [officer]);
  const legal = [
    [
      tr("Privacy Policy", "गोपनीयता नीति", "गोपनीयता धोरण"),
      tr(
        "Use fictional data only. Reports and uploaded files are stored on the demo server. Your language and theme are saved in this browser. Do not include personal or confidential information.",
        "केवल काल्पनिक जानकारी दें। शिकायत और फ़ाइलें डेमो सर्वर पर और भाषा व थीम ब्राउज़र में रखी जाती हैं। निजी जानकारी न दें।",
        "फक्त काल्पनिक माहिती द्या. तक्रारी व फाइल्स नमुना सर्व्हरवर आणि भाषा व थीम ब्राउझरमध्ये साठतात. खाजगी माहिती देऊ नका.",
      ),
    ],
    [
      tr("Terms of Service", "सेवा शर्तें", "सेवेच्या अटी"),
      tr(
        "For demonstration only. Use synthetic examples and your own authorized account. This service cannot contact government departments or emergency services.",
        "केवल डेमो के लिए। काल्पनिक उदाहरण और अपना अधिकृत खाता इस्तेमाल करें। यह सरकारी या आपात सेवा नहीं है।",
        "फक्त प्रात्यक्षिकासाठी. काल्पनिक उदाहरणे व स्वतःचे अधिकृत खाते वापरा. ही शासकीय किंवा आपत्कालीन सेवा नाही.",
      ),
    ],
    [
      tr("Accessibility", "सुगम्यता", "सुलभता"),
      tr(
        "Use Tab to move between controls, Enter to follow links and Escape to close the menu. The page respects reduced motion. Choose a language and theme in the footer.",
        "Tab से आगे जाएँ, Enter से लिंक खोलें और Escape से मेनू बंद करें। नीचे भाषा और थीम बदलें। कम गति का विकल्प समर्थित है।",
        "Tab ने पुढे जा, Enter ने दुवा उघडा, Escape ने मेनू बंद करा. खाली भाषा व थीम निवडा. कमी हालचालींचा पर्याय समर्थित आहे.",
      ),
    ],
  ];
  const repo = "https://github.com/swamiabhishek45/Samadhan-AI";
  const groups = [
    [
      tr("Product", "उत्पाद", "उत्पादन"),
      [
        ["AI Chat", "/intake"],
        [
          tr("Voice Assistant", "वॉइस सहायक", "आवाज सहाय्यक"),
          lab ? "/citizen/voice" : "#channels",
        ],
        [t("track"), "/track"],
        [tr("Officer Portal", "अधिकारी पोर्टल", "अधिकारी पोर्टल"), officerPath],
      ],
    ],
    [
      tr("Platform", "मंच", "व्यासपीठ"),
      [
        ...nav.slice(0, 3),
        [tr("Responsible AI", "ज़िम्मेदार AI", "जबाबदार AI"), "#about"],
      ],
    ],
    [
      tr("Resources", "संसाधन", "संसाधने"),
      [
        [tr("Documentation", "दस्तावेज़", "दस्तऐवज"), repo + "#readme"],
        ["GitHub", repo],
        [t("help"), "#help"],
        ["FAQs", "#faq"],
      ],
    ],
  ] as const;
  const actions = (
    <>
      <a className="signin" href={signedIn ? "/dashboard" : "/login"}>
        {login}
      </a>
      <Button asChild>
        <a href={signedIn ? "/intake" : "/register"}>
          {get}
          <ArrowRight />
        </a>
      </Button>
    </>
  );
  return (
    <MotionConfig reducedMotion="user">
      <LazyMotion features={animations}>
        <div
          className="site"
          id="top"
          onClick={(event) => {
            const a = (event.target as Element).closest("a");
            if (!a) return;
            toggle(false);
            if (
              event.ctrlKey ||
              event.metaKey ||
              event.altKey ||
              event.shiftKey
            )
              return;
            const href = a.getAttribute("href") || "";
            if (navigate && href.startsWith("/") && href !== officerPath) {
              event.preventDefault();
              navigate(href);
            }
          }}
          onKeyDown={(e) => {
            if (open && e.key === "Escape") {
              toggle(false);
              menu.current?.focus();
            }
          }}
        >
          <a className="skip-link" href="#content">
            {t("skip")}
          </a>
          <header
            onBlur={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget)) toggle(false);
            }}
          >
            <div className="bound">
              <Brand />
              <nav id="site-nav" className={open ? "expanded" : ""}>
                {nav.map(([x, url]) => (
                  <a key={url} href={url}>
                    {x}
                  </a>
                ))}
                <div className="drawer-actions">{actions}</div>
              </nav>
              <div className="tools">
                <Language />
                <div className="desktop-actions">{actions}</div>
                <button
                  ref={menu}
                  aria-label={t("menu")}
                  aria-expanded={open}
                  aria-controls="site-nav"
                  onClick={() => toggle(!open)}
                >
                  {open ? <X /> : <Menu />}
                </button>
              </div>
            </div>
          </header>
          <main id="content" tabIndex={-1}>
            <section className="intro">
              <div className="bound">
                <div className="copy">
                  <span className="eyeline">
                    {tr(
                      "Agentic AI for smarter governance",
                      "बेहतर प्रशासन के लिए एजेंटिक AI",
                      "सक्षम प्रशासनासाठी एजंटिक AI",
                    )}
                  </span>
                  <h1>
                    {tr(
                      "Every voice heard.",
                      "हर आवाज़ सुनी जाए।",
                      "तुमच्या समस्या ऐकल्या जातील.",
                    )}{" "}
                    <span>
                      {tr(
                        "Every grievance addressed.",
                        "हर शिकायत पर कार्रवाई।",
                        "प्रत्येक तक्रारीवर कार्यवाही.",
                      )}
                    </span>
                  </h1>
                  <p>
                    {tr(
                      "Report public issues in your own language. Samadhan AI understands your concerns, connects you with the right department and helps you track progress until resolution.",
                      "अपनी भाषा में समस्या बताएँ। Samadhan AI आपकी शिकायत समझता है, सही विभाग तक पहुँचाता है और समाधान तक प्रगति दिखाता है।",
                      "स्वतःच्या भाषेत समस्या सांगा. Samadhan AI तक्रार समजून घेते, योग्य विभागाकडे पाठवते आणि निराकरण होईपर्यंत प्रगती दाखवते.",
                    )}
                  </p>
                  <div className="ctas">
                    <Button asChild>
                      <a href="/intake">
                        {tr(
                          "Report a Grievance",
                          "शिकायत दर्ज करें",
                          "तक्रार नोंदवा",
                        )}
                        <ArrowRight />
                      </a>
                    </Button>
                    <Button variant="secondary" asChild>
                      <a href="/track">
                        {tr("Track My Grievance", "स्थिति देखें", "मागोवा घ्या")}
                      </a>
                    </Button>
                  </div>
                  <small>
                    <ShieldCheck />
                    {tr(
                      "Multilingual. Transparent. Human-supervised.",
                      "बहुभाषी। पारदर्शी। मानव निगरानी में।",
                      "बहुभाषिक. पारदर्शक. मानवी देखरेखीखाली.",
                    )}
                  </small>
                </div>
                <Preview />
              </div>
            </section>
            <div className="bound capabilities">
              <small>
                {tr(
                  "Demonstration capabilities",
                  "डेमो की क्षमताएँ",
                  "प्रात्यक्षिकाची व्याप्ती",
                )}
              </small>
              <div className="numbers">
                {[
                  tr(
                    "Mock government departments",
                    "नमूना सरकारी विभाग",
                    "नमुना सरकारी विभाग",
                  ),
                  tr(
                    "Grievance subcategories",
                    "शिकायत उपश्रेणियाँ",
                    "तक्रार उपश्रेणी",
                  ),
                  tr("Supported languages", "समर्थित भाषाएँ", "समर्थित भाषा"),
                  tr("Communication channels", "संपर्क माध्यम", "संपर्क माध्यमे"),
                ].map((x, i) => (
                  <div key={x}>
                    <strong>{[20, 30, 3, 3][i]}</strong>
                    {x}
                  </div>
                ))}
              </div>
            </div>
            <section className="bound">
              <Challenge />
            </section>
            <Block
              id="how"
              band="wash"
              label={tr(
                "From complaint to resolution",
                "शिकायत से समाधान तक",
                "तक्रारीपासून निराकरणापर्यंत",
              )}
              title={tr(
                "Four simple steps. One intelligent system.",
                "चार आसान कदम। एक बुद्धिमान प्रणाली।",
                "चार सोपे टप्पे. एक बुद्धिमान प्रणाली.",
              )}
            >
              <Process />
            </Block>
            <Block
              id="features"
              demo
              label={tr(
                "Powered by agentic AI",
                "एजेंटिक AI से संचालित",
                "एजंटिक AI आधारित",
              )}
              title={tr(
                "More than a chatbot. An intelligent grievance ecosystem.",
                "चैट से आगे। शिकायत प्रबंधन की एकीकृत प्रणाली।",
                "संवादापलीकडे. तक्रार व्यवस्थापनाची एकत्रित प्रणाली.",
              )}
            >
              <Features />
            </Block>
            <Block
              id="channels"
              band="wash"
              label={tr(
                "Accessible to everyone",
                "सभी के लिए सुलभ",
                "सर्वांसाठी सुलभ",
              )}
              title={tr(
                "Your language. Your channel. Your convenience.",
                "आपकी भाषा। आपका माध्यम। आपकी सुविधा।",
                "तुमची भाषा. तुमचे माध्यम. तुमची सोय.",
              )}
            >
              <Channels lab={lab} />
            </Block>
            <Block
              id="departments"
              title={tr(
                "Whatever the issue, reach the right department.",
                "समस्या कोई भी हो, सही विभाग तक पहुँचें।",
                "समस्या कोणतीही असो, योग्य विभागापर्यंत पोहोचा.",
              )}
            >
              <Categories />
            </Block>
            <Block
              id="workflow"
              band="night"
              label={tr(
                "Behind the intelligence",
                "प्रणाली के भीतर",
                "प्रणालीच्या आत",
              )}
              title={tr(
                "Multiple AI capabilities. One coordinated mission.",
                "कई AI क्षमताएँ। एक साझा लक्ष्य।",
                "अनेक AI क्षमता. एक उद्दिष्ट.",
              )}
              demo
            >
              <p>
                {tr(
                  "Select a step to explore how AI components understand complaints, retrieve evidence, detect patterns and recommend accountable actions.",
                  "देखें कि AI शिकायत समझने, प्रमाण खोजने और कार्रवाई सुझाने में कैसे मदद करता है।",
                  "AI तक्रार समजून घेणे, पुरावे शोधणे आणि कृती सुचवणे यासाठी कशी मदत करते ते पाहा.",
                )}
              </p>
              <Workflow />
            </Block>
            <Block
              id="officers"
              label={tr(
                "Built for better governance",
                "बेहतर प्रशासन के लिए",
                "चांगल्या प्रशासनासाठी",
              )}
              title={tr(
                "Empowering officers to act before problems escalate.",
                "समस्या बढ़ने से पहले अधिकारी कार्रवाई कर सकें।",
                "समस्या वाढण्याआधी अधिकाऱ्यांना कृती करता येते.",
              )}
            >
              <Officer />
              <div className="benefits">
                {[
                  tr(
                    "Prioritize critical complaints",
                    "गंभीर मामलों को प्राथमिकता",
                    "गंभीर प्रकरणांना प्राधान्य",
                  ),
                  tr(
                    "Identify potential delays",
                    "देरी की आशंका पहचानें",
                    "विलंब आधीच ओळखा",
                  ),
                  tr(
                    "Make evidence-backed decisions",
                    "प्रमाण पर आधारित निर्णय",
                    "पुराव्यावर आधारित निर्णय",
                  ),
                ].map((x) => (
                  <b key={x}>
                    <Check />
                    {x}
                  </b>
                ))}
              </div>
              <Button asChild>
                <a href={officerPath}>
                  {tr(
                    "Explore Officer Portal",
                    "अधिकारी पोर्टल देखें",
                    "अधिकारी पोर्टल पाहा",
                  )}
                  <ArrowRight />
                </a>
              </Button>
            </Block>
            <Block
              id="about"
              band="wash"
              title={tr(
                "Intelligent by design. Accountable by default.",
                "बुद्धिमान प्रणाली। हर कदम पर जवाबदेही।",
                "बुद्धिमान रचना. प्रत्येक टप्प्यावर जबाबदारी.",
              )}
            >
              <div className="principles">
                {(
                  [
                    [
                      ShieldCheck,
                      tr("Human oversight", "मानव निगरानी", "मानवी देखरेख"),
                      tr(
                        "Authorized people review sensitive or uncertain cases.",
                        "अधिकृत व्यक्ति संवेदनशील या अनिश्चित मामले जाँचते हैं।",
                        "अधिकृत व्यक्ती संवेदनशील व अनिश्चित प्रकरणे तपासतात.",
                      ),
                    ],
                    [
                      Fingerprint,
                      tr("Privacy first", "गोपनीयता पहले", "गोपनीयतेला प्राधान्य"),
                      tr(
                        "Account and department permissions restrict access to case details.",
                        "खाते और विभाग की अनुमति से ही विवरण मिलता है।",
                        "खाते व विभागाच्या परवानगीनुसार तपशील दिसतात.",
                      ),
                    ],
                    [
                      Eye,
                      tr(
                        "Transparent decisions",
                        "पारदर्शी निर्णय",
                        "पारदर्शक निर्णय",
                      ),
                      tr(
                        "Officers can inspect evidence and concise explanations for recommendations.",
                        "अधिकारी सुझाव के प्रमाण और कारण देख सकते हैं।",
                        "अधिकारी शिफारशीचे पुरावे व कारणे पाहू शकतात.",
                      ),
                    ],
                    [
                      ScrollText,
                      tr(
                        "Accountable actions",
                        "जवाबदेह कार्रवाई",
                        "जबाबदार कृती",
                      ),
                      tr(
                        "Important actions are authorized, checked and recorded.",
                        "महत्वपूर्ण कार्रवाई की अनुमति, जाँच और रिकॉर्ड रखे जाते हैं।",
                        "महत्त्वाच्या कृतींना परवानगी घेऊन तपासणी व नोंद होते.",
                      ),
                    ],
                  ] as const
                ).map(([Icon, title, text]) => (
                  <article key={title}>
                    <Icon />
                    <h3>{title}</h3>
                    <p>{text}</p>
                  </article>
                ))}
              </div>
            </Block>
            <Block
              id="help"
              title={tr(
                "Frequently asked questions",
                "अक्सर पूछे जाने वाले प्रश्न",
                "वारंवार विचारले जाणारे प्रश्न",
              )}
            >
              <div id="faq">
                <Questions />
              </div>
            </Block>
            <Block
              id="start"
              band="closing"
              title={tr(
                "Better governance begins with being heard.",
                "बेहतर प्रशासन सुनने से शुरू होता है।",
                "चांगल्या प्रशासनाची सुरुवात ऐकण्यापासून होते.",
              )}
            >
              <p>
                {tr(
                  "A simpler way to report problems. An intelligent way to manage them. A transparent path toward resolution.",
                  "समस्या बताना सरल। प्रबंधन समझदारी से। समाधान का रास्ता पारदर्शी।",
                  "समस्या सांगणे सोपे. व्यवस्थापन बुद्धिमान. निराकरणाचा मार्ग पारदर्शक.",
                )}
              </p>
              <div className="ctas">
                <Button asChild>
                  <a href="/intake">
                    {tr(
                      "Report Your First Grievance",
                      "पहली शिकायत दर्ज करें",
                      "पहिली तक्रार नोंदवा",
                    )}
                    <ArrowRight />
                  </a>
                </Button>
                <a href="#features">
                  {tr("Explore the Platform", "मंच देखें", "व्यासपीठ पाहा")}
                </a>
              </div>
            </Block>
          </main>
          <footer className="bound">
            <div className="columns">
              <div>
                <Brand />
                <p>
                  {tr(
                    "Intelligent grievance redressal for accessible and accountable governance.",
                    "सुलभ और जवाबदेह प्रशासन के लिए शिकायत निवारण।",
                    "सुलभ आणि जबाबदार प्रशासनासाठी तक्रार निवारण.",
                  )}
                </p>
              </div>
              {groups.map(([title, links]) => (
                <div key={title}>
                  <b>{title}</b>
                  {links.map(([text, url]) => (
                    <a key={url} href={url}>
                      {text}
                    </a>
                  ))}
                </div>
              ))}
              <div>
                <b>{tr("Legal", "कानूनी", "कायदेशीर")}</b>
                {legal.map(([title], i) => (
                  <button
                    key={title}
                    onClick={() => {
                      show(i);
                      dialog.current?.showModal();
                    }}
                  >
                    {title}
                  </button>
                ))}
              </div>
            </div>
            <div className="between">
              <p>
                {tr(
                  "Built for HackFusion 4.0. Demonstration platform using synthetic grievance data.",
                  "HackFusion 4.0 के लिए निर्मित। कृत्रिम शिकायत डेटा पर आधारित डेमो।",
                  "HackFusion 4.0 साठी निर्मित. कृत्रिम तक्रार माहितीवर आधारित प्रात्यक्षिक.",
                )}
              </p>
              <div className="tools">
                <Language footer />
                <button
                  aria-label={tr("Dark theme", "गहरी थीम", "गडद थीम")}
                  aria-pressed={dark}
                  onClick={() => {
                    setDarkTheme(!dark);
                    theme(!dark);
                  }}
                >
                  {dark ? <Sun /> : <Moon />}
                </button>
              </div>
            </div>
          </footer>
          <dialog ref={dialog} aria-labelledby="legal-heading">
            <button
              aria-label={tr("Close", "बंद करें", "बंद करा")}
              onClick={() => dialog.current?.close()}
            >
              <X />
            </button>
            <h3 id="legal-heading">{legal[info][0]}</h3>
            <p>{legal[info][1]}</p>
          </dialog>
        </div>
      </LazyMotion>
    </MotionConfig>
  );
}
