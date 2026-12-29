import { Link } from "react-router-dom";
import { Megaphone, Clock3, CircleHelp, ArrowDownRight, ArrowRight, AudioLines, Bot, Bus, Check, ChevronRight, Droplets, FileCheck2, GraduationCap, HeartPulse, Landmark, Languages, LockKeyhole, MessageCircle, ScanSearch, Shield, ShieldCheck, Sprout, Trash2, Waypoints, Zap } from "lucide-react";
import { Button } from "./components/ui/button";
import { useLang } from "./i18n";

export function ProductPreview() {
  const { tr } = useLang();
  return (
    <div className="product-preview">
      <div className="preview-window">
        <div className="preview-top">
          <span className="preview-logo"><Bot size={17} /></span>
          <div><b>{tr("Grievance assistant", "शिकायत सहायक", "तक्रार सहाय्यक")}</b><small>Samadhan AI</small></div>
          <span className="preview-demo">{tr("Demo", "डेमो", "प्रात्यक्षिक")}</span>
        </div>
        <div className="preview-content">
          <div className="preview-citizen">{tr("The water supply in my locality stopped yesterday.", "मेरे इलाके में कल से पानी नहीं आ रहा है।", "माझ्या परिसरात कालपासून पाणी येत नाही.")}</div>
          <div className="preview-answer"><Bot size={17} /><p>{tr("I can help. Let’s review the details before you submit.", "मैं मदद कर सकता हूँ। भेजने से पहले जानकारी की समीक्षा करें।", "मी मदत करू शकतो. पाठवण्यापूर्वी तपशील पडताळूया.")}</p></div>
          <div className="preview-receipt">
            <span className="tile-icon"><Droplets /></span>
            <div><b>{tr("Water supply interruption", "जल आपूर्ति में रुकावट", "पाणीपुरवठा खंडित")}</b><small className="record-id">SAM-DEMO-0248</small></div>
            <span className="preview-check"><Check size={15} /></span>
          </div>
          <div className="preview-note"><LockKeyhole size={13} />{tr("Example tracking card", "ट्रैकिंग कार्ड का उदाहरण", "मागोवा कार्डाचे उदाहरण")}</div>
        </div>
      </div>
    </div>
  );
}

export function Home() {
  const { t, tr } = useLang();
  const report = tr("Report an issue", "समस्या दर्ज करें", "समस्या नोंदवा");
  const shortcuts = [
    [Megaphone, report, tr("Start a new draft", "नया मसौदा बनाएँ", "नवीन मसुदा तयार करा"), "/intake"],
    [Clock3, t("track"), tr("Check the latest status", "ताज़ा स्थिति देखें", "सद्यस्थिती पाहा"), "/track"],
    [ShieldCheck, t("how"), tr("See the review process", "समीक्षा प्रक्रिया देखें", "पडताळणी प्रक्रिया पाहा"), "/#how"],
    [CircleHelp, t("help"), tr("Privacy and support", "गोपनीयता और सहायता", "गोपनीयता आणि मदत"), "/#help"],
  ] as const;
  const categories = [
    [Waypoints, tr("Roads & infrastructure", "सड़कें और बुनियादी ढाँचा", "रस्ते आणि पायाभूत सुविधा")],
    [Droplets, tr("Water supply", "जल आपूर्ति", "पाणीपुरवठा")],
    [Trash2, tr("Waste management", "कचरा प्रबंधन", "कचरा व्यवस्थापन")],
    [Zap, tr("Electricity", "बिजली", "वीज")],
    [HeartPulse, tr("Public health", "जन स्वास्थ्य", "सार्वजनिक आरोग्य")],
    [GraduationCap, tr("Education", "शिक्षा", "शिक्षण")],
    [Shield, tr("Public safety", "जन सुरक्षा", "सार्वजनिक सुरक्षा")],
    [Landmark, tr("Government services", "सरकारी सेवाएँ", "शासकीय सेवा")],
    [Sprout, tr("Agriculture", "कृषि", "शेती")],
    [Bus, tr("Public transport", "सार्वजनिक परिवहन", "सार्वजनिक वाहतूक")],
  ] as const;
  const steps = [
    [MessageCircle, t("describe"), t("describeBody")],
    [Bot, tr("Prepare your draft", "मसौदा तैयार करें", "मसुदा तयार करा"), t("reviewBody")],
    [FileCheck2, tr("Send for review", "समीक्षा के लिए भेजें", "पडताळणीसाठी पाठवा"), tr("Confirm your details so the appropriate department can review the grievance.", "अपनी जानकारी की पुष्टि करें ताकि उचित विभाग शिकायत की समीक्षा कर सके।", "योग्य विभाग तक्रार तपासू शकेल यासाठी तपशीलांची पुष्टी करा.")],
    [ScanSearch, t("follow"), t("followBody")],
  ] as const;
  const lab = import.meta.env.VITE_PHASE10_LAB === "true";
  const channels = [
    [MessageCircle, tr("Web chat", "वेब चैट", "वेब चॅट"), tr("Describe your issue and review your draft online.", "ऑनलाइन समस्या बताएँ और मसौदा देखें।", "ऑनलाइन समस्या सांगा आणि मसुदा तपासा."), "/intake"],
    [AudioLines, tr("Voice assistant", "वॉइस सहायक", "आवाज सहाय्यक"), tr("Dictate your report in the local demonstration.", "स्थानीय डेमो में बोलकर शिकायत दर्ज करें।", "स्थानिक प्रात्यक्षिकात बोलून तक्रार नोंदवा."), lab ? "/citizen/voice" : null],
    [MessageCircle, "WhatsApp", tr("Try a simulated message in the sandbox.", "सैंडबॉक्स में संदेश का परीक्षण करें।", "सँडबॉक्समध्ये संदेशाची चाचणी करा."), lab ? "/whatsapp-sandbox" : null],
  ] as const;
  return (
    <>
      <section className="landing-hero">
        <div className="public-wrap landing-grid">
          <div className="landing-copy">
            <span className="hero-tag">{tr("Citizen grievance portal", "नागरिक शिकायत पोर्टल", "नागरिक तक्रार पोर्टल")}</span>
            <h1>{t("hero1")} <span>{t("hero2")}</span></h1>
            <p>{t("intro")}</p>
            <div className="landing-actions">
              <Button asChild><Link to="/intake">{report}<ArrowRight size={17} /></Link></Button>
              <Button asChild variant="secondary"><Link to="/track"><ScanSearch size={17} />{t("track")}</Link></Button>
            </div>
          </div>
        </div>
      </section>
      <nav className="public-wrap service-links" aria-label={tr("Quick links", "त्वरित लिंक", "जलद दुवे")}>
        {shortcuts.map(([Icon, title, description, to]) => (
          <Link key={to} to={to}>
            <span className="tile-icon"><Icon /></span>
            <span><strong>{title}</strong><small>{description}</small></span>
            <ChevronRight size={16} />
          </Link>
        ))}
      </nav>
      <section className="public-wrap landing-section" id="how">
        <div className="landing-heading"><h2>{t("how")}</h2><p>{t("guide")}</p></div>
        <div className="workflow-tiles">
          {steps.map(([Icon, title, detail], index) => (
            <article key={title}><div><span className="tile-icon"><Icon /></span><span className="step-number">0{index + 1}</span></div><h3>{title}</h3><p>{detail}</p></article>
          ))}
        </div>
      </section>
      <section className="landing-band" id="departments">
        <div className="public-wrap landing-section">
          <div className="landing-heading"><h2>{tr("What can you report?", "आप क्या दर्ज कर सकते हैं?", "तुम्ही काय नोंदवू शकता?")}</h2><p>{tr("Explore common public services covered by the demonstration.", "डेमो में शामिल सार्वजनिक सेवाएँ देखें।", "प्रात्यक्षिकातील सार्वजनिक सेवा पाहा.")}</p></div>
          <ul className="category-grid">{categories.map(([Icon, title]) => <li key={title}><Icon size={21} />{title}</li>)}</ul>
        </div>
      </section>
      <section className="public-wrap landing-section" id="features">
        <div className="landing-heading"><h2>{tr("Report in the way that suits you", "अपनी सुविधा के अनुसार शिकायत करें", "तुमच्या सोयीनुसार तक्रार करा")}</h2></div>
        <div className="channel-grid">{channels.map(([Icon, title, body, to]) => (
          <article key={title}><span className="tile-icon"><Icon /></span><h3>{title}</h3><p>{body}</p>
            {to ? <Link to={to}>{tr("Open", "खोलें", "उघडा")} <ChevronRight size={16} /></Link>
              : <small>{tr("Available in the local demo", "स्थानीय डेमो में उपलब्ध", "स्थानिक प्रात्यक्षिकात उपलब्ध")}</small>}
          </article>
        ))}</div>
      </section>
      <section className="landing-band" id="help">
        <div className="public-wrap landing-section">
          <div className="landing-heading"><h2>{t("help")}</h2><p>{t("helpBody")}</p></div>
          <div className="channel-grid">
            {([[LockKeyhole, "private", "privateBody"], [ShieldCheck, "human", "humanBody"], [Languages, "languages", "languagesBody"]] as const).map(([Icon, title, body]) =>
              <article key={title}><span className="tile-icon"><Icon /></span><h3>{t(title)}</h3><p>{t(body)}</p></article>
            )}
          </div>
          <Button className="mt-6" asChild variant="secondary"><Link to="/intake">{report}<ArrowDownRight size={16} /></Link></Button>
        </div>
      </section>
    </>
  );
}
