import { useState } from "react";
import {
  ArrowRight,
  Check,
  ChevronDown,
  FileText,
  GitBranch,
  Landmark,
  MessageCircle,
  ShieldCheck,
  UserCheck,
  Clock3,
  Search,
  GitMerge,
  Sparkles,
  ClipboardList,
} from "lucide-react";
import { useLang } from "../i18n";

export function Challenge() {
  const { tr } = useLang();
  return (
    <div className="challenge">
      <div>
        <small>{tr("The challenge", "चुनौती", "आव्हान")}</small>
        <h2>
          {tr(
            "Public problems shouldn’t require complicated processes.",
            "जन समस्याओं के लिए जटिल प्रक्रियाएँ क्यों?",
            "सार्वजनिक समस्यांसाठी गुंतागुंतीची प्रक्रिया कशाला?",
          )}
        </h2>
        <p>
          {tr(
            "Long forms and language barriers make reporting difficult. A complaint sent to the wrong office may be filed twice. Citizens wait longer and have little visibility into what happens next.",
            "लंबे फ़ॉर्म और भाषा की बाधाएँ शिकायत करना कठिन बनाते हैं। गलत विभाग में पहुँचने पर दोबारा शिकायत करनी पड़ सकती है। देरी होती है और स्थिति स्पष्ट नहीं रहती।",
            "मोठे अर्ज आणि भाषेच्या अडचणींमुळे तक्रार करणे कठीण होते. चुकीच्या विभागात गेल्यास पुन्हा तक्रार करावी लागते. विलंब होतो आणि पुढील स्थिती कळत नाही.",
          )}
        </p>
      </div>
      <div className="compare">
        <b>{tr("Traditional process", "पारंपरिक प्रक्रिया", "पारंपरिक प्रक्रिया")}</b>
        <div className="row">
          <FileText />
          {tr("Form", "फ़ॉर्म", "अर्ज")}
          <GitBranch />
          {tr("Transfer", "स्थानांतरण", "हस्तांतरण")}
          <Clock3 />
          {tr("Wait", "प्रतीक्षा", "प्रतीक्षा")}
        </div>
        <b>Samadhan AI</b>
        <div className="row">
          <MessageCircle />
          <span className="wire" />
          <Sparkles />
          <span className="wire" />
          <Landmark />
          <span className="wire" />
          <Check />
        </div>
      </div>
    </div>
  );
}
export function Workflow() {
  const { tr } = useLang();
  const [active, set] = useState(0);
  const nodes = [
    [
      MessageCircle,
      tr("Citizen input", "नागरिक की बात", "नागरिकाचे म्हणणे"),
      tr(
        "A citizen describes the problem in their own words.",
        "नागरिक अपनी भाषा में समस्या बताते हैं।",
        "नागरिक स्वतःच्या शब्दांत समस्या सांगतात.",
      ),
    ],
    [
      ClipboardList,
      tr("Intake agent", "विवरण संग्रह", "तपशील संकलन"),
      tr(
        "Collect missing details and prepare a draft for confirmation.",
        "अधूरी जानकारी लें और पुष्टि के लिए मसौदा बनाएँ।",
        "उर्वरित माहिती घेऊन पुष्टीसाठी मसुदा बनवा.",
      ),
    ],
    [
      Sparkles,
      tr("Classification agent", "वर्गीकरण", "वर्गीकरण"),
      tr(
        "Suggest a category from the service catalog.",
        "सेवा सूची से श्रेणी सुझाएँ।",
        "सेवा सूचीमधून श्रेणी सुचवा.",
      ),
    ],
    [
      ShieldCheck,
      tr(
        "Safety and policy gate",
        "सुरक्षा और नीति जाँच",
        "सुरक्षा आणि धोरण तपासणी",
      ),
      tr(
        "Check sensitivity and confidence. Refer uncertain cases to authorized staff.",
        "संवेदनशीलता जाँचें। अनिश्चित मामले अधिकृत अधिकारी को भेजें।",
        "संवेदनशीलता तपासा. अनिश्चित प्रकरणे अधिकृत अधिकाऱ्यांकडे पाठवा.",
      ),
    ],
    [
      Search,
      tr("Historical intelligence", "पिछले मामले", "जुनी प्रकरणे"),
      tr(
        "Find relevant past resolutions for comparison.",
        "तुलना के लिए पुराने समाधान खोजें।",
        "तुलनेसाठी पूर्वीची निराकरणे शोधा.",
      ),
    ],
    [
      GitMerge,
      tr("Duplicate detection", "दोहराव जाँच", "समानता तपासणी"),
      tr(
        "Flag related issues without losing individual references.",
        "अलग पहचान रखते हुए समान शिकायतें खोजें।",
        "स्वतंत्र क्रमांक राखून समान तक्रारी शोधा.",
      ),
    ],
    [
      FileText,
      tr("Resolution recommendation", "समाधान सुझाव", "उपाय सुचवणे"),
      tr(
        "Propose a next step with supporting evidence.",
        "प्रमाण के साथ अगला कदम सुझाएँ।",
        "पुराव्यासह पुढील कृती सुचवा.",
      ),
    ],
    [
      Landmark,
      tr("Department assignment", "विभाग चयन", "विभाग निवड"),
      tr(
        "Route validated reports to the responsible team.",
        "सत्यापित शिकायत ज़िम्मेदार विभाग को भेजें।",
        "तपासलेली तक्रार संबंधित विभागाला पाठवा.",
      ),
    ],
    [
      Clock3,
      tr("SLA monitoring", "समय सीमा निगरानी", "मुदतीचे निरीक्षण"),
      tr(
        "Flag approaching deadlines for officer attention.",
        "नज़दीकी समय सीमा की सूचना दें।",
        "जवळ आलेल्या मुदतीची सूचना द्या.",
      ),
    ],
    [
      UserCheck,
      tr("Human review", "मानव समीक्षा", "मानवी तपासणी"),
      tr(
        "An authorized reviewer checks the case before it proceeds.",
        "अधिकृत अधिकारी आगे बढ़ने से पहले जाँचते हैं।",
        "पुढे जाण्याआधी अधिकृत अधिकारी तपासतात.",
      ),
    ],
  ] as const;
  return (
    <div className="graph">
      <div className="nodes">
        {nodes.map(([Icon, title], i) => (
          <button
            key={title}
            aria-pressed={active === i}
            onClick={() => set(i)}
          >
            <Icon />
            {i === 9 ? <GitBranch /> : <code>0{i + 1}</code>}
            {title}
          </button>
        ))}
      </div>
      <div className="node-info" aria-live="polite">
        <b>{nodes[active][1]}</b>
        <p>{nodes[active][2]}</p>
        <button onClick={() => set(active === 9 ? 4 : (active + 1) % 9)}>
          {tr("Next step", "अगला चरण", "पुढील टप्पा")}
          <ArrowRight />
        </button>
      </div>
    </div>
  );
}
export function Questions() {
  const { tr } = useLang();
  const faq = [
    [
      tr("What is Samadhan AI?", "Samadhan AI क्या है?", "Samadhan AI म्हणजे काय?"),
      tr(
        "A multilingual platform for reporting public issues, routing them to departments and following their progress.",
        "सार्वजनिक समस्याएँ दर्ज करने, विभाग तक भेजने और स्थिति जानने का बहुभाषी मंच।",
        "सार्वजनिक समस्या नोंदवण्यासाठी, विभागाकडे पाठवण्यासाठी आणि मागोवा घेण्यासाठी बहुभाषिक मंच.",
      ),
    ],
    [
      tr(
        "How do I submit a grievance?",
        "शिकायत कैसे दर्ज करूँ?",
        "तक्रार कशी नोंदवू?",
      ),
      tr(
        "Sign in, describe the issue and answer follow-up questions. Review and confirm your draft to register it.",
        "साइन इन करें, समस्या बताएँ और प्रश्नों के उत्तर दें। मसौदा जाँचकर पुष्टि करें।",
        "साइन इन करा, समस्या सांगा आणि प्रश्नांची उत्तरे द्या. मसुदा तपासून पुष्टी करा.",
      ),
    ],
    [
      tr(
        "Which languages are supported?",
        "कौन सी भाषाएँ उपलब्ध हैं?",
        "कोणत्या भाषा उपलब्ध आहेत?",
      ),
      tr(
        "English, Hindi and Marathi.",
        "अंग्रेज़ी, हिंदी और मराठी।",
        "इंग्रजी, हिंदी आणि मराठी.",
      ),
    ],
    [
      tr(
        "Can I report an issue using my voice?",
        "क्या मैं बोलकर शिकायत कर सकता हूँ?",
        "मी बोलून तक्रार करू शकतो का?",
      ),
      tr(
        "Voice input is available in the local demo with a compatible browser. Check the transcript before submitting.",
        "स्थानीय डेमो में समर्थित ब्राउज़र से बोल सकते हैं। भेजने से पहले शब्द जाँचें।",
        "स्थानिक नमुन्यात समर्थित ब्राउझरमध्ये बोलू शकता. पाठवण्यापूर्वी मजकूर तपासा.",
      ),
    ],
    [
      tr(
        "How can I track my complaint?",
        "शिकायत की स्थिति कैसे देखें?",
        "तक्रारीचा मागोवा कसा घ्यावा?",
      ),
      tr(
        "Sign in to the original account and enter the tracking ID or open My grievances.",
        "उसी खाते में साइन इन करें और ट्रैकिंग आईडी डालें या मेरी शिकायतें खोलें।",
        "त्याच खात्यात साइन इन करून क्रमांक टाका किंवा माझ्या तक्रारी उघडा.",
      ),
    ],
    [
      tr(
        "What happens to sensitive complaints?",
        "संवेदनशील शिकायतों का क्या होता है?",
        "संवेदनशील तक्रारींचे काय होते?",
      ),
      tr(
        "They require review by an authorized person before further action.",
        "आगे की कार्रवाई से पहले अधिकृत व्यक्ति जाँच करता है।",
        "पुढील कारवाईपूर्वी अधिकृत व्यक्ती तपासते.",
      ),
    ],
    [
      tr(
        "Does AI automatically resolve every grievance?",
        "क्या AI हर शिकायत खुद हल करता है?",
        "AI प्रत्येक तक्रार स्वतः सोडवते का?",
      ),
      tr(
        "No. Policy checks limit automation. Officers review sensitive and uncertain cases.",
        "नहीं। नीति स्वचालन को सीमित करती है। अधिकारी संवेदनशील या अनिश्चित मामलों की जाँच करते हैं।",
        "नाही. धोरणामुळे स्वयंचलित कृती मर्यादित आहेत. अधिकारी संवेदनशील व अनिश्चित प्रकरणे तपासतात.",
      ),
    ],
    [
      tr(
        "Can I reopen an unresolved complaint?",
        "क्या शिकायत फिर खोल सकते हैं?",
        "तक्रार पुन्हा उघडता येते का?",
      ),
      tr(
        "Open the proposed resolution. If reopening is available, explain what remains unresolved and submit feedback.",
        "प्रस्तावित समाधान खोलें। यदि दोबारा खोलने का विकल्प है तो कारण देकर प्रतिक्रिया भेजें।",
        "प्रस्तावित निराकरण उघडा. पुन्हा उघडण्याचा पर्याय असल्यास कारण देऊन अभिप्राय पाठवा.",
      ),
    ],
    [
      tr(
        "Is Samadhan AI an official government platform?",
        "क्या यह आधिकारिक सरकारी मंच है?",
        "हे अधिकृत सरकारी व्यासपीठ आहे का?",
      ),
      tr(
        "No. This hackathon demonstration uses synthetic data and mock integrations. It cannot file a real government complaint.",
        "नहीं। इस हैकाथॉन डेमो में कृत्रिम डेटा और नकली सेवाएँ हैं। यह वास्तविक सरकारी शिकायत दर्ज नहीं करता।",
        "नाही. या हॅकाथॉन नमुन्यात कृत्रिम माहिती व प्रात्यक्षिक सेवा आहेत. येथे खरी सरकारी तक्रार नोंदवली जात नाही.",
      ),
    ],
  ];
  const [open, set] = useState(-1);
  return (
    <div className="questions">
      {faq.map(([q, a], i) => (
        <div key={i}>
          <h3>
            <button
              aria-controls={"q" + i}
              aria-expanded={open === i}
              onClick={() => set(open === i ? -1 : i)}
            >
              {q}
              <ChevronDown />
            </button>
          </h3>
          <div id={"q" + i} aria-hidden={open !== i}>
            <p>{a}</p>
          </div>
        </div>
      ))}
    </div>
  );
}
