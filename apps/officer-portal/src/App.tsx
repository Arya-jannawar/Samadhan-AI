import { SemanticPilot } from "./semanticPilot";
import { PilotIntake } from "./pilotIntake";
import { Button } from "./components/ui/button";
import { useState, useSyncExternalStore } from "react";
import {
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useNavigate,
} from "react-router-dom";
import { useForm } from "react-hook-form";
import {
  Landmark,
  Inbox,
  ShieldCheck,
  Activity,
  LogOut,

  LockKeyhole,
  Globe,
} from "lucide-react";
import { ApiError, session } from "./api";
import { access, adminSchemas } from "./contracts";
import {
  Language,
  useText,
  useLabel,
  pretty,
  useRead,
  Notice,
  Pager,
  Panel,
} from "./ui";
import { Queue, CasePage } from "./cases";
import { Analytics, Intake } from "./operations";
import { Workflow } from "./intelligence";

function Login() {
  const {
      register,
      handleSubmit,
      formState: { isSubmitting },
    } = useForm<{ email: string; password: string }>(),
    [error, setFailed] = useState(""),
    t = useText(),
    label = useLabel();
  return (
    <main className="login" id="main" tabIndex={-1}>
      <div className="login-intro">
        <div className="brand">
          <Landmark /> Samadhan AI
        </div>
        <p className="prototype">HackFusion prototype</p>
        <h1>
          {t(
            "Officer workspace",
            "अधिकारी कार्यक्षेत्र",
            "अधिकारी कार्यक्षेत्र",
          )}
        </h1>
        <p>{t("Review, route and resolve departmental cases.", "विभागीय मामलों की समीक्षा करें, उन्हें भेजें और सुलझाएँ।", "विभागीय प्रकरणे तपासा, पुढे पाठवा आणि सोडवा.")}</p>
      </div>
      <form
        onSubmit={handleSubmit(async (v) => {
          setFailed("");
          try {
            await session.login(v.email, v.password);
          } catch (e) {
            setFailed(e instanceof ApiError && e.status === 401
              ? t("Email or password was not accepted.","ईमेल या पासवर्ड स्वीकार नहीं हुआ।","ईमेल किंवा पासवर्ड स्वीकारला गेला नाही.")
              : t("The authentication service is unavailable. Check the local launcher.","लॉगिन सेवा उपलब्ध नहीं है। स्थानीय लॉन्चर जाँचें।","प्रवेश सेवा उपलब्ध नाही. स्थानिक लाँचर तपासा."));
          }
        })}
      >
        <LockKeyhole />
        <h2>{t("Staff sign in", "कर्मचारी लॉगिन", "कर्मचारी लॉगिन")}</h2>
        <label>
          {label("Email address")}
          <input
            required
            type="email"
            autoComplete="username"
            {...register("email")}
          />
        </label>
        <label>
          {label("Password")}
          <input
            required
            type="password"
            autoComplete="current-password"
            {...register("password")}
          />
        </label>
        {error && <p role="alert">{error}</p>}
        {import.meta.env.VITE_PHASE10_LAB === "true" && (
          <p className="lab-hint">
            Fictional lab staff: <code>officer@phase9.example.com</code> (password from lab setup).
          </p>
        )}
        <Button variant="primary" disabled={isSubmitting}>
          {label("Sign in")}
        </Button>
      </form>
    </main>
  );
}
function Admin({ audit }: { audit: boolean }) {
  const [section, setSection] = useState<keyof typeof adminSchemas>(
      audit ? "audit" : "departments",
    ),
    [page, setPage] = useState(0),
    [filter, setCorrelation] = useState("");
  const query = useRead<Record<string, string | number | boolean | null>[]>(
    "/casework/admin/" +
      section +
      "?limit=20&offset=" +
      page * 20 +
      (filter ? "&correlation=" + encodeURIComponent(filter) : ""),
    adminSchemas[section],
  );
  return (
    <>
      <h1>{audit ? "Audit review" : "Administration"}</h1>
      <Panel title={audit ? "Human case decisions" : "Directory and access"}>
        {!audit && (
          <label>
            Directory
            <select
              value={section}
              onChange={(e) => {
                setSection(e.target.value as keyof typeof adminSchemas);
                setPage(0);
              }}
            >
              {[
                "departments",
                "categories",
                "users",
                "grants",
                "assignments",
              ].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
        )}
        {audit && (
          <label>
            Correlation ID
            <input
              value={filter}
              onChange={(e) => {
                setCorrelation(e.target.value);
                setPage(0);
              }}
            />
          </label>
        )}
        <Notice error={query.error} />
        {query.isPending ? (
          "Loading…"
        ) : !query.data?.length ? (
          "No entries available."
        ) : (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {Object.keys(query.data[0]).map((k) => (
                    <th key={k}>{pretty(k)}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {query.data.map((r, i) => (
                  <tr key={i}>
                    {Object.entries(r).map(([k, v]) => (
                      <td key={k}>{typeof v === "boolean" ? (v ? "Yes" : "No") : v === null ? (k === "department" ? "Global" : "Unknown") : k === "code" && String(v).includes("_") ? pretty(String(v)) : String(v)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pager page={page} set={setPage} more={query.data?.length === 20} />
      </Panel>
    </>
  );
}
function Desk() {
  const q = useRead("/casework/access", access),
    [selected, setDepartment] = useState(""),
    nav = useNavigate(),
    t = useText(),
    label = useLabel(),
    dep =
      q.data?.departments.find((x) => x.id === selected) ??
      q.data?.departments[0];
  return (
    <div className="workspace">
      <aside>
        <Link className="brand" to="/">
          <Landmark />
          Samadhan AI
        </Link>
        <small>Officer workspace</small>
        <nav>
          {dep && (
            <NavLink to="/" end>
              <Inbox />
              {t("Case queue", "प्रकरण सूची", "प्रकरण सूची")}
            </NavLink>
          )}
          {dep && (
            <NavLink to="/workflow">
              <Activity />
              {label("Workflow monitor")}
            </NavLink>
          )}
          {dep && <NavLink to="/analytics"><Activity/>Department analytics</NavLink>}
          {q.data?.admin && q.data.audit && <NavLink to="/intake"><Inbox/>Initial review</NavLink>}
          {q.data?.admin && (
            <NavLink to="/admin">
              <Landmark />
              {label("Administration")}
            </NavLink>
          )}
          {q.data?.audit && (
            <NavLink to="/audit">
              <ShieldCheck />
              {label("Audit review")}
            </NavLink>
          )}
        </nav>
        <Button variant="ghost" className="logout" onClick={() => session.logout()}>
          <LogOut />
          {t("Sign out", "साइन आउट", "साइन आउट")}
        </Button>
      </aside>
      <div className="content">
        <header>
          <span>Department workspace</span>
          <strong>{session.get()?.display_name}</strong>
        </header>
        <main id="main" tabIndex={-1}>
          <Notice error={q.error} />
          {q.isPending ? (
            "Loading workspace…"
          ) : (
            <>
              {dep && (
                <label className="scope">
                  {label("Department")}
                  <select
                    value={dep.id}
                    onChange={(e) => {
                      setDepartment(e.target.value);
                      nav("/");
                    }}
                  >
                    {q.data?.departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <Routes>
                <Route
                  path="/"
                  element={
                    dep ? (
                      <><Queue key={dep.id} dep={dep.id} />{import.meta.env.VITE_NATIVE_FIXTURE_PILOT === "true" && <><PilotIntake /><SemanticPilot /></>}</>
                    ) : q.data?.admin ? (
                      <Navigate to="/admin" />
                    ) : (
                      <p>No department access for this account.</p>
                    )
                  }
                />
                {dep && (
                  <Route
                    path="/cases/:id"
                    element={
                      <CasePage key={dep.id} dep={dep.id} manage={dep.assign} audit={q.data?.audit} />
                    }
                  />
                )}{" "}
                {dep && <Route path="/workflow" element={<Workflow key={dep.id} dep={dep.id} />} />}{" "}
                {q.data?.admin && (
                  <Route
                    path="/admin"
                    element={<Admin key="admin" audit={false} />}
                  />
                )}
                {q.data?.audit && (
                  <Route path="/audit" element={<Admin key="audit" audit />} />
                )}
                {dep && <Route path="/analytics" element={<Analytics dep={dep.id}/>}/>}
                {q.data?.admin && q.data.audit && <Route path="/intake" element={<Intake/>}/>}
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
export default function App() {
  const [lang, setLanguage] = useState("en"),
    user = useSyncExternalStore(session.subscribe, session.get);
  return (
    <Language.Provider value={lang}>
      <a className="skip" href="#main">
        {lang === "hi" ? "मुख्य भाग पर जाएँ" : lang === "mr" ? "मुख्य मजकुरावर जा" : "Skip to content"}
      </a>
      <label className="lang">
        <Globe size={15} />
        <select
          aria-label="Language"
          value={lang}
          onChange={(e) => {
            setLanguage(e.target.value);
            document.documentElement.lang = e.target.value;
          }}
        >
          <option value="en">English</option>
          <option value="hi">हिन्दी</option>
          <option value="mr">मराठी</option>
        </select>
      </label>
      {user ? <Desk key={user.id} /> : <Login />}
    </Language.Provider>
  );
}
