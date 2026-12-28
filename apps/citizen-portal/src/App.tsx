import { Routes, Route, Link } from "react-router-dom";
import { Shell, Home } from "./shell";
import { Auth, Protected } from "./auth";
import { Dashboard, Lookup, Tracking } from "./dashboard";
import { NewDraft, DraftPage } from "./intake";
import { useLang } from "./i18n";
export default function App() {
  const { t } = useLang();
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<Home />} />
        <Route path="login" element={<Auth key="login" />} />
        <Route path="register" element={<Auth key="register" registering />} />
        <Route element={<Protected />}>
          <Route path="dashboard" element={<Dashboard />} />
          <Route path="intake" element={<NewDraft />} />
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
