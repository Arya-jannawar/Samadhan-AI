import { Home } from "./site/Home";
import { Routes, Route, Link } from "react-router-dom";
import { Shell } from "./shell";
import { Auth, Protected } from "./auth";
import { Dashboard, Lookup, Tracking, MyGrievances, SettingsPage, UpdatesPage } from "./dashboard";
import { NewDraft, DraftPage } from "./intake";
import { useLang } from "./i18n";
export default function App() {
  const { t } = useLang();
  return (
    <Routes>
      <Route index element={<Home />} />
      <Route element={<Shell />}>
        <Route path="login" element={<Auth key="login" />} />
        <Route path="register" element={<Auth key="register" registering />} />
        <Route element={<Protected />}>
          <Route path="dashboard" element={<Dashboard />} />
          <Route path="citizen/dashboard" element={<Dashboard />} />
          <Route path="intake" element={<NewDraft key="intake" />} />
          <Route path="citizen/chat" element={<NewDraft key="chat" />} />
          <Route path="citizen/grievances" element={<MyGrievances />} />
          <Route path="citizen/grievances/:id" element={<Tracking />} />
          <Route path="citizen/settings" element={<SettingsPage />} />
          <Route path="citizen/notifications" element={<UpdatesPage />} />
          {import.meta.env.VITE_PHASE10_LAB === "true" && (
            <Route path="whatsapp-sandbox" element={<NewDraft key="whatsapp" whatsapp />} />
          )}
          {import.meta.env.VITE_PHASE10_LAB === "true" && (
            <>
              <Route path="citizen/whatsapp" element={<NewDraft key="whatsapp-alias" whatsapp />} />
              <Route path="citizen/voice" element={<NewDraft key="voice" voiceMode />} />
            </>
          )}
          <Route path="draft/:id" element={<DraftPage />} />
          <Route path="track" element={<Lookup />} />
          <Route path="track/:id" element={<Tracking />} />
        </Route>
        <Route
          path="*"
          element={
            <section className="gov-container py-16 text-center">
              <h1 className="gov-section-title">{t("noPage")}</h1>
              <Link
                className="mt-4 inline-block font-semibold text-gov-blue hover:underline"
                to="/"
              >
                {t("home")}
              </Link>
            </section>
          }
        />
      </Route>
    </Routes>
  );
}
