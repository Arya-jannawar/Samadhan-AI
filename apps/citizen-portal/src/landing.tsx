import { Bot, Check, Droplets, LockKeyhole } from "lucide-react";
import { useLang } from "./i18n";

export function ProductPreview() {
  const { tr } = useLang();
  return (
    <div className="product-preview">
      <div className="preview-window">
        <div className="preview-top">
          <span className="preview-logo">
            <Bot size={17} />
          </span>
          <div>
            <b>{tr("Grievance assistant", "शिकायत सहायक", "तक्रार सहाय्यक")}</b>
            <small>Samadhan AI</small>
          </div>
          <span className="preview-demo">{tr("Demo", "डेमो", "प्रात्यक्षिक")}</span>
        </div>
        <div className="preview-content">
          <div className="preview-citizen">
            {tr(
              "The water supply in my locality stopped yesterday.",
              "मेरे इलाके में कल से पानी नहीं आ रहा है।",
              "माझ्या परिसरात कालपासून पाणी येत नाही.",
            )}
          </div>
          <div className="preview-answer">
            <Bot size={17} />
            <p>
              {tr(
                "I can help. Let’s review the details before you submit.",
                "मैं मदद कर सकता हूँ। भेजने से पहले जानकारी की समीक्षा करें।",
                "मी मदत करू शकतो. पाठवण्यापूर्वी तपशील पडताळूया.",
              )}
            </p>
          </div>
          <div className="preview-receipt">
            <span className="tile-icon">
              <Droplets />
            </span>
            <div>
              <b>
                {tr(
                  "Water supply interruption",
                  "जल आपूर्ति में रुकावट",
                  "पाणीपुरवठा खंडित",
                )}
              </b>
              <small className="record-id">SAM-DEMO-0248</small>
            </div>
            <span className="preview-check">
              <Check size={15} />
            </span>
          </div>
          <div className="preview-note">
            <LockKeyhole size={13} />
            {tr(
              "Example tracking card",
              "ट्रैकिंग कार्ड का उदाहरण",
              "मागोवा कार्डाचे उदाहरण",
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
