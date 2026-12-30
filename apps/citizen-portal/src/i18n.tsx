import {
  createContext,
  useContext,
  useEffect,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import type { Locale } from "./contracts";
const words = {
  portal: ["Citizen Portal", "नागरिक पोर्टल", "नागरिक पोर्टल"],
  prototype: [
    "Independent civic services project",
    "स्वतंत्र नागरिक सेवा परियोजना",
    "स्वतंत्र नागरी सेवा प्रकल्प",
  ],
  home: ["Home", "मुखपृष्ठ", "मुख्यपृष्ठ"],
  how: ["How it works", "यह कैसे काम करता है", "सेवा कशी चालते"],
  help: ["Help & accessibility", "सहायता और सुगम्यता", "मदत व सुलभता"],
  login: ["Sign in", "साइन इन", "साइन इन"],
  register: ["Create account", "खाता बनाएँ", "खाते तयार करा"],
  logout: ["Sign out", "साइन आउट", "साइन आउट"],
  dashboard: ["My dashboard", "मेरा डैशबोर्ड", "माझा डॅशबोर्ड"],
  language: ["Language", "भाषा", "भाषा"],
  skip: ["Skip to content", "मुख्य भाग पर जाएँ", "मुख्य मजकुरावर जा"],
  eyebrow: [
    "Community grievance services",
    "सामुदायिक शिकायत सेवा",
    "सामुदायिक तक्रार सेवा",
  ],
  hero1: ["Report a problem.", "आपकी आवाज़ मायने रखती है।", "तुमच्या समस्यांना आवाज द्या."],
  hero2: ["Improve your city.", "हर चरण पर नज़र रखें।", "प्रत्येक टप्पा पाहा."],
  intro: [
    "Submit a grievance in your language and track its progress with Samadhan AI.",
    "स्थानीय समस्या दर्ज करें, अपनी भाषा में उसकी जाँच करें और उसकी स्थिति देखें।",
    "स्थानिक समस्या नोंदवा, आपल्या भाषेत तपासा आणि तिची स्थिती पाहा.",
  ],
  submit: ["Submit a grievance", "शिकायत दर्ज करें", "तक्रार नोंदवा"],
  track: ["Track a grievance", "शिकायत की स्थिति", "तक्रारीचा मागोवा"],
  private: ["Private by design", "गोपनीयता का ध्यान", "गोपनीयतेची काळजी"],
  privateBody: [
    "Your account gives you access to your own drafts and registered grievances.",
    "अपने खाते से केवल अपने मसौदे और शिकायतें देखें।",
    "तुमच्या खात्यातून तुमचेच मसुदे आणि नोंदलेल्या तक्रारी पाहा.",
  ],
  human: ["Human oversight", "मानवीय समीक्षा", "मानवी देखरेख"],
  humanBody: [
    "Sensitive and uncertain cases require human review. You confirm every submission.",
    "संवेदनशील और अनिश्चित मामलों की मानवीय समीक्षा होती है। हर शिकायत की पुष्टि आप करते हैं।",
    "संवेदनशील व अनिश्चित प्रकरणांसाठी मानवी पडताळणी आवश्यक आहे. प्रत्येक तक्रारीची पुष्टी तुम्ही करता.",
  ],
  languages: ["Three languages", "तीन भाषाएँ", "तीन भाषा"],
  languagesBody: [
    "Use the portal in English, Hindi or Marathi.",
    "अंग्रेज़ी, हिंदी या मराठी में पोर्टल का उपयोग करें।",
    "पोर्टल इंग्रजी, हिंदी किंवा मराठीत वापरा.",
  ],
  guide: [
    "A simple path from reporting to tracking.",
    "शिकायत से स्थिति जानने तक आसान चरण।",
    "नोंदणीपासून मागोव्यापर्यंत सोपे टप्पे.",
  ],
  describe: ["Describe your issue", "समस्या बताएँ", "समस्या सांगा"],
  chatAssistant: [
    "Samadhan assistant",
    "समाधान सहायक",
    "समाधान सहाय्यक",
  ],
  chatYou: ["You", "आप", "तुम्ही"],
  chatPlaceholder: [
    "Describe what happened in your own words…",
    "अपने शब्दों में बताएँ क्या हुआ…",
    "काय घडले ते आपल्या शब्दांत सांगा…",
  ],
  chatStartHint: [
    "Send your message to start a confidential draft. You will review and confirm before anything is registered.",
    "गोपनीय मसौदा शुरू करने के लिए संदेश भेजें। पंजीकरण से पहले आप समीक्षा और पुष्टि करेंगे।",
    "गोपनीय मसुदा सुरू करण्यासाठी संदेश पाठवा. नोंदणीपूर्वी तुम्ही तपासणी व पुष्टी कराल.",
  ],
  describeBody: [
    "Tell us what happened and add any broad location details you know.",
    "क्या हुआ और स्थान की सामान्य जानकारी दें।",
    "काय घडले आणि ठिकाणाची साधारण माहिती द्या.",
  ],
  review: ["Review and confirm", "जाँच और पुष्टि", "तपासणी व पुष्टी"],
  reviewBody: [
    "Check the server-generated preview and confirm when the details are right.",
    "सर्वर का पूर्वावलोकन जाँचें और सही होने पर पुष्टि करें।",
    "सर्व्हरवरील पूर्वावलोकन तपासा आणि माहिती योग्य असल्यास पुष्टी करा.",
  ],
  follow: [
    "Follow your grievance",
    "अपनी शिकायत देखें",
    "तक्रारीचा मागोवा घ्या",
  ],
  followBody: [
    "Use your tracking reference to see recorded status updates.",
    "दर्ज स्थिति देखने के लिए अपनी संदर्भ संख्या का उपयोग करें।",
    "नोंदवलेली स्थिती पाहण्यासाठी संदर्भ क्रमांक वापरा.",
  ],
  helpBody: [
    "Use Tab to move between controls and Enter to activate links. Choose a language in the header. Sign in to view private services.",
    "नियंत्रणों के लिए Tab और लिंक खोलने के लिए Enter दबाएँ। ऊपर भाषा चुनें। निजी सेवाओं के लिए साइन इन करें।",
    "नियंत्रणांमध्ये जाण्यासाठी Tab आणि दुवे उघडण्यासाठी Enter दाबा. वर भाषा निवडा. खाजगी सेवांसाठी साइन इन करा.",
  ],
  email: ["Email address", "ईमेल पता", "ईमेल पत्ता"],
  password: ["Password", "पासवर्ड", "पासवर्ड"],
  name: ["Display name", "नाम", "नाव"],
  passwordHint: [
    "Use 12–128 characters.",
    "12–128 अक्षर उपयोग करें।",
    "१२–१२८ अक्षरे वापरा.",
  ],
  required: [
    "Check the highlighted fields.",
    "चिह्नित फ़ील्ड जाँचें।",
    "दर्शवलेली माहिती तपासा.",
  ],
  created: [
    "Account created. Sign in to continue.",
    "खाता बन गया। जारी रखने के लिए साइन इन करें।",
    "खाते तयार झाले. पुढे जाण्यासाठी साइन इन करा.",
  ],
  loading: ["Loading…", "लोड हो रहा है…", "लोड होत आहे…"],
  wait: ["Please wait…", "कृपया प्रतीक्षा करें…", "कृपया थांबा…"],
  retry: ["Try again", "फिर कोशिश करें", "पुन्हा प्रयत्न करा"],
  error: [
    "This request could not be completed. Check your connection and refresh the record before trying again.",
    "अनुरोध पूरा नहीं हुआ। दोबारा प्रयास से पहले कनेक्शन और रिकॉर्ड जाँचें।",
    "विनंती पूर्ण झाली नाही. पुन्हा प्रयत्न करण्यापूर्वी जोडणी व नोंद तपासा.",
  ],
  unauth: [
    "Sign in to continue.",
    "आगे बढ़ने के लिए साइन इन करें।",
    "पुढे जाण्यासाठी साइन इन करा.",
  ],
  invalidLogin: [
    "Check your email and password.",
    "ईमेल और पासवर्ड जाँचें।",
    "ईमेल व पासवर्ड तपासा.",
  ],
  hidden: [
    "This record is unavailable for this account.",
    "यह रिकॉर्ड इस खाते के लिए उपलब्ध नहीं है।",
    "ही नोंद या खात्यासाठी उपलब्ध नाही.",
  ],
  stale: [
    "The record or preview changed. Load a fresh preview before confirming.",
    "रिकॉर्ड या पूर्वावलोकन बदल गया। पुष्टि से पहले नया पूर्वावलोकन लें।",
    "नोंद किंवा पूर्वावलोकन बदलले. पुष्टीपूर्वी नवीन पूर्वावलोकन पाहा.",
  ],
  drafts: ["My drafts", "मेरे मसौदे", "माझे मसुदे"],
  cases: ["My grievances", "मेरी शिकायतें", "माझ्या तक्रारी"],
  empty: [
    "No records on this page.",
    "इस पृष्ठ पर कोई रिकॉर्ड नहीं है।",
    "या पृष्ठावर नोंदी नाहीत.",
  ],
  prev: ["Previous", "पिछला", "मागील"],
  next: ["Next", "अगला", "पुढील"],
  reference: ["Tracking reference", "संदर्भ संख्या", "संदर्भ क्रमांक"],
  lookup: ["Find grievance", "शिकायत खोजें", "तक्रार शोधा"],
  timeline: ["Status history", "स्थिति इतिहास", "स्थितीचा इतिहास"],
  feedback: [
    "Feedback and disputes",
    "प्रतिक्रिया और आपत्ति",
    "अभिप्राय व हरकत",
  ],
  unavailable: [
    "Online feedback and dispute submission are currently unavailable.",
    "ऑनलाइन प्रतिक्रिया और आपत्ति अभी उपलब्ध नहीं हैं।",
    "ऑनलाइन अभिप्राय आणि हरकत सध्या उपलब्ध नाहीत.",
  ],
  description: ["Grievance description", "शिकायत विवरण", "तक्रारीचा तपशील"],
  locality: ["Locality", "इलाका", "परिसर"],
  taluka: ["Taluka", "तालुका", "तालुका"],
  optional: ["Optional", "वैकल्पिक", "ऐच्छिक"],
  save: ["Save draft", "मसौदा सहेजें", "मसुदा जतन करा"],
  edit: ["Edit details", "विवरण बदलें", "तपशील बदला"],
  cancel: ["Cancel", "रद्द करें", "रद्द करा"],
  local: ["Local analysis", "स्थानीय विश्लेषण", "स्थानिक विश्लेषण"],
  localNote: [
    "A local rules-based service organizes your details. You can change them before registration.",
    "स्थानीय नियम-आधारित सेवा विवरण व्यवस्थित करती है। पंजीकरण से पहले आप बदलाव कर सकते हैं।",
    "स्थानिक नियमांवर आधारित सेवा माहिती मांडते. नोंदणीपूर्वी तुम्ही बदल करू शकता.",
  ],
  analyze: ["Analyze draft", "मसौदे का विश्लेषण", "मसुदा तपासा"],
  structuredAnalyze: [
    "Structured summary (AI lab)",
    "संरचित सारांश (AI लैब)",
    "संरचित सारांश (AI लॅब)",
  ],
  structuredNote: [
    "OpenAI first, Groq fallback. Approved fictional water fixtures only; verbatim text is not sent.",
    "पहले OpenAI, फिर Groq। केवल अनुमोदित काल्पनिक पानी के उदाहरण; मूल पाठ नहीं भेजा जाता।",
    "प्रथम OpenAI, नंतर Groq. फक्त मंजूर काल्पनिक पाण्याचे उदाहरण; मूळ मजकूर पाठविला जात नाही.",
  ],
  structuredSummary: [
    "Structured summary",
    "संरचित सारांश",
    "संरचित सारांश",
  ],
  questions: ["Clarifications", "स्पष्टीकरण", "स्पष्टीकरण"],
  answer: ["Your answer", "आपका उत्तर", "तुमचे उत्तर"],
  send: ["Send answer", "उत्तर भेजें", "उत्तर पाठवा"],
  unknown: ["I don’t know", "मुझे पता नहीं", "माहीत नाही"],
  preview: ["Review preview", "पूर्वावलोकन देखें", "पूर्वावलोकन पाहा"],
  agree: [
    "I have reviewed these details and confirm this grievance.",
    "मैंने विवरण जाँचा है और इस शिकायत की पुष्टि करता/करती हूँ।",
    "मी तपशील तपासले असून या तक्रारीची पुष्टी करतो/करते.",
  ],
  confirm: ["Confirm registration", "पंजीकरण की पुष्टि", "नोंदणीची पुष्टी"],
  category: [
    "Proposed category ID",
    "प्रस्तावित श्रेणी आईडी",
    "प्रस्तावित श्रेणी आयडी",
  ],
  dept: [
    "Proposed department ID",
    "प्रस्तावित विभाग आईडी",
    "प्रस्तावित विभाग आयडी",
  ],
  noProposal: ["Undetermined", "अनिर्धारित", "निश्चित नाही"],
  reviewNeeded: [
    "Human review required",
    "मानवीय समीक्षा आवश्यक",
    "मानवी पडताळणी आवश्यक",
  ],
  workflow: [
    "Guided workflow",
    "निर्देशित कार्यप्रवाह",
    "मार्गदर्शित कार्यप्रवाह",
  ],
  workflowNote: [
    "Optional isolated session. Restarting the backend loses the session; the saved draft remains.",
    "वैकल्पिक स्थानीय सत्र। सर्वर रीस्टार्ट से सत्र समाप्त होगा; मसौदा सहेजा रहेगा।",
    "ऐच्छिक स्थानिक सत्र. सर्व्हर रीस्टार्ट झाल्यास सत्र संपेल; मसुदा जतन राहील.",
  ],
  start: [
    "Start guided session",
    "निर्देशित सत्र शुरू करें",
    "मार्गदर्शित सत्र सुरू करा",
  ],
  recheck: ["Check again", "फिर जाँचें", "पुन्हा तपासा"],
  classificationReviewNote: [
    "Answer the questions above, then run Analyze draft (or Structured summary) and tap Check again so the workflow can propose a category.",
    "ऊपर के प्रश्नों के उत्तर दें, फिर Analyze draft चलाएँ और Check again दबाएँ ताकि श्रेणी का प्रस्ताव बन सके।",
    "वरील प्रश्नांची उत्तरे द्या, मग Analyze draft चालवा आणि Check again दाबा जेणेकरून वर्गीकरणाचा प्रस्ताव तयार होईल.",
  ],
  refresh: ["Refresh", "रीफ़्रेश", "रीफ्रेश"],
  lost: [
    "Guided session is unavailable or expired. Reopen the saved draft to continue.",
    "निर्देशित सत्र उपलब्ध नहीं है या समाप्त हो गया है। सहेजा मसौदा फिर खोलें।",
    "मार्गदर्शित सत्र उपलब्ध नाही किंवा संपले आहे. जतन केलेला मसुदा पुन्हा उघडा.",
  ],
  manual: ["Return to drafts", "मसौदों पर लौटें", "मसुद्यांकडे परत जा"],
  submitted: ["Submitted", "दर्ज किया गया", "नोंदवले"],
  status: ["Status", "स्थिति", "स्थिती"],
  menu: ["Navigation", "नेविगेशन", "दुवे"],
  signinTrack: [
    "Sign in to look up your private tracking reference.",
    "अपना संदर्भ देखने के लिए साइन इन करें।",
    "आपला संदर्भ पाहण्यासाठी साइन इन करा.",
  ],
  newAccount: ["New to Samadhan AI?", "पहली बार आए हैं?", "प्रथमच आला आहात?"],
  existing: [
    "Already registered?",
    "पहले से पंजीकृत हैं?",
    "आधीच नोंदणी केली आहे?",
  ],
  back: ["Back to dashboard", "डैशबोर्ड पर लौटें", "डॅशबोर्डवर परत"],
  onset: ["When it began", "शुरुआत", "सुरुवात"],
  answers: ["Your supplied details", "आपके दिए विवरण", "तुम्ही दिलेले तपशील"],
  noPage: ["Page unavailable", "पृष्ठ उपलब्ध नहीं है", "पृष्ठ उपलब्ध नाही"],
  secure: [
    "Secure citizen access",
    "सुरक्षित नागरिक प्रवेश",
    "सुरक्षित नागरिक प्रवेश",
  ],
} as const;
type Key = keyof typeof words;
const labels: Record<string, [string, string, string]> = {
  awaiting_human_review: [
    "Awaiting human review",
    "मानवीय समीक्षा लंबित",
    "मानवी पडताळणी प्रलंबित",
  ],
  registered: ["Registered", "पंजीकृत", "नोंदणीकृत"],
  routed: ["Routed", "विभाग को भेजा", "विभागाकडे पाठवले"],
  in_progress: ["In progress", "कार्य जारी", "काम सुरू"],
  resolved: ["Resolved", "समाधान हुआ", "निकाली"],
  closed: ["Closed", "बंद", "बंद"],
  reopened: ["Reopened", "फिर खोला गया", "पुन्हा उघडले"],
  captured: ["Draft", "मसौदा", "मसुदा"],
  confirmed: ["Confirmed", "पुष्टि हुई", "पुष्टी झाली"],
  awaiting_clarification: [
    "Awaiting clarification",
    "स्पष्टीकरण लंबित",
    "स्पष्टीकरण प्रलंबित",
  ],
  awaiting_citizen_confirmation: [
    "Awaiting confirmation",
    "पुष्टि लंबित",
    "पुष्टी प्रलंबित",
  ],
  needs_human_review: ["Needs review", "समीक्षा आवश्यक", "पडताळणी आवश्यक"],
  abandoned: ["Abandoned", "छोड़ा गया", "सोडलेला"],
  classification_review: [
    "Classification review",
    "वर्गीकरण समीक्षा",
    "वर्गीकरण पडताळणी",
  ],
  sensitive_review: [
    "Sensitive-case review",
    "संवेदनशील मामले की समीक्षा",
    "संवेदनशील प्रकरणाची पडताळणी",
  ],
  clarification: words.questions.slice() as [string, string, string],
  confirmation: words.confirm.slice() as [string, string, string],
  cancelled: ["Cancelled", "रद्द", "रद्द"],
  reconcile: [
    "Check the saved record",
    "सहेजा रिकॉर्ड जाँचें",
    "जतन केलेली नोंद तपासा",
  ],
};
const locales = { en: 0, hi: 1, mr: 2 };
const Context = createContext<{
  locale: Locale;
  setLocale: (v: Locale) => void;
}>({ locale: "en", setLocale: () => {} });
function readLocale(): Locale {
  const stored = localStorage.getItem("samadhan.language");
  return stored === "hi" || stored === "mr" ? stored : "en";
}
function subscribeLocale(listener: () => void) {
  window.addEventListener("samadhan-language", listener);
  return () => window.removeEventListener("samadhan-language", listener);
}
function setLocale(value: Locale) {
  localStorage.setItem("samadhan.language", value);
  window.dispatchEvent(new Event("samadhan-language"));
}
export function LocaleProvider({ children }: { children: ReactNode }) {
  const locale = useSyncExternalStore(subscribeLocale, readLocale, (): Locale => "en");
  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);
  return (
    <Context.Provider value={{ locale, setLocale }}>
      {children}
    </Context.Provider>
  );
}
export function useLang() {
  const { locale, setLocale } = useContext(Context);
  return {
    locale,
    setLocale,
    t: (k: Key) => words[k][locales[locale]],
    tr: (en: string, hi: string, mr: string) => [en, hi, mr][locales[locale]],
    label: (k: string) =>
      labels[k]?.[locales[locale]] ?? k.replaceAll("_", " "),
    date: (s: string | null) =>
      s
        ? new Intl.DateTimeFormat(locale + "-IN", {
            dateStyle: "medium",
            timeStyle: "short",
          }).format(new Date(s))
        : "—",
  };
}
