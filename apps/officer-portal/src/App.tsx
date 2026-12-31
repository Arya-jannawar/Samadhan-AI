import { LivePolicy, LiveInbox } from "./livePolicy";
import { SemanticPilot } from "./semanticPilot";
import { PilotIntake } from "./pilotIntake";
import { Button } from "./components/ui/button";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { useForm } from "react-hook-form";
import {
  Landmark,
  Inbox,
  ShieldCheck,
  Activity,
  LayoutDashboard,
  ClipboardList,
  Clock3,
  BookOpen,
  GitMerge,
  BarChart3,
  Search,
  Menu,
  X,
  Moon,
  Sun,
  LogOut,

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
import { Analytics, Intake, IntakeReview } from "./operations";
import { Workflow } from "./intelligence";
import { isDarkTheme, setDarkTheme } from "../../../packages/ui/theme";
import { CaseExplorer, SlaBoard } from "./desks";
import { MyDepartmentTasks } from "./departmentTasks";
import { IntegrationManagement } from "./integrations";
import { EvaluationDashboard } from "./evaluation";

function Login() {
  const {
      register,
      handleSubmit,
      formState: { isSubmitting },
    } = useForm<{ email: string; password: string }>(),
    [error, setFailed] = useState(""),
    [entering, setEntering] = useState(false),
    t = useText(),
    label = useLabel();
  return (
    <main className="login" id="main" tabIndex={-1}>
      <div className="login-intro">
        <img src="/municipal.png" alt="" />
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
        <div className="brand"><Landmark size={20}/> Samadhan AI</div>
        <h2>{t("Staff sign in", "कर्मचारी लॉगिन", "कर्मचारी लॉगिन")}</h2>
        {import.meta.env.VITE_DEMO_LOGIN === "true" && <>
          <p className="demo-caption">{t("Choose a demo role","डेमो भूमिका चुनें","डेमो भूमिका निवडा")}</p>
          <p className="demo-caption">{t("Password for every demo account: Demo-Lab-2026!","सभी डेमो खातों का पासवर्ड: Demo-Lab-2026!","सर्व डेमो खात्यांसाठी पासवर्ड: Demo-Lab-2026!")}</p>
          <div className="demo-roles">
            {([
              ["duty", t("Duty officer","ड्यूटी अधिकारी","कर्तव्य अधिकारी"), ClipboardList],
              ["police", t("Police","पुलिस","पोलीस"), ShieldCheck],
              ["supervisor", t("Supervisor","पर्यवेक्षक","पर्यवेक्षक"), Inbox],
              ["senior", t("Senior officer","वरिष्ठ अधिकारी","वरिष्ठ अधिकारी"), Landmark],
            ] as const).map(([role, title, Icon]) =>
              <Button type="button" key={role} disabled={entering || isSubmitting}
                onClick={async () => {
                  setEntering(true);
                  setFailed("");
                  try {
                    await session.demo(role);
                  } catch {
                    setFailed(t("Demo account unavailable.","डेमो खाता उपलब्ध नहीं है।","डेमो खाते उपलब्ध नाही."));
                    setEntering(false);
                  }
                }}><Icon size={16}/>{title}</Button>)}
          </div>
          <div className="signin-divider">{t("or use your email","या ईमेल से","किंवा ईमेलने")}</div>
        </>}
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
        <Button variant="primary" disabled={isSubmitting || entering}>
          {label("Sign in")}
        </Button>
        {import.meta.env.VITE_DEMO_LOGIN === "true" && (
          <a className="portal-switch" href="http://127.0.0.1:5173/login">
            {t("Citizen sign-in","नागरिक लॉगिन","नागरिक लॉगिन")}
          </a>
        )}
      </form>
    </main>
  );
}
function Admin({ audit, initial = "departments" }: { audit: boolean; initial?: Exclude<keyof typeof adminSchemas, "audit"> }) {
  const [section, setSection] = useState<keyof typeof adminSchemas>(
      audit ? "audit" : initial,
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
      <div className="officer-heading">
        <div><h1>{audit ? "Audit review" : "Administration"}</h1>
        <p>{audit ? "Inspect authorized human decisions by correlation ID." : "Review the department directory, category policies and account permissions."}</p></div>
      </div>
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
type NavItem = { to: string; label: string; icon: typeof Landmark };

function Desk({ controls }: { controls: React.ReactNode }) {
  const q = useRead("/casework/access", access),
    [selected, setDepartment] = useState(""),
    nav = useNavigate(),
    t = useText(),
    label = useLabel(),
    location = useLocation(),
    dep =
      q.data?.departments.find((x) => x.id === selected) ??
      q.data?.departments[0];
  const [menu, setMenu] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const [command, setCommand] = useState("");
  const menuOpen = menu === location.key;
  const openSearch = () => { setCommand(""); dialog.current?.showModal(); };
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && dialog.current && !dialog.current.open) {
        event.preventDefault();
        dialog.current.showModal();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const sections: { title: string; items: NavItem[] }[] = [
    { title: "Workspace", items: dep ? [
      { to: "/", label: "Overview", icon: LayoutDashboard },
      { to: "/officer/grievances", label: "All grievances", icon: Inbox },
      { to: "/officer/assigned", label: "Assigned to me", icon: ClipboardList },
      { to: "/officer/reviews", label: "Review queue", icon: ShieldCheck },
      { to: "/officer/incidents", label: "Incidents", icon: GitMerge },
      { to: "/officer/work-orders", label: "Work orders", icon: ClipboardList },
    ] : [] },
    { title: "Intelligence", items: dep ? [
      { to: "/officer/sla", label: "SLA monitor", icon: Clock3 },
      { to: "/officer/escalations", label: "Escalations", icon: ShieldCheck },
      { to: "/officer/knowledge", label: "Historical evidence", icon: BookOpen },
      { to: "/workflow", label: label("Workflow monitor"), icon: Activity },
      { to: "/analytics", label: "Department analytics", icon: BarChart3 },
    ] : [] },
    { title: "Management", items: [
      ...(q.data?.admin && q.data.audit && import.meta.env.VITE_LIVE_POLICY==="true" ? [{to:"/policy",label:"Live policy",icon:Clock3}] : []),
      ...(q.data?.admin && q.data.audit ? [{ to: "/intake", label: "Initial review", icon: Inbox }] : []),
      ...(q.data?.admin ? [{ to: "/admin", label: label("Administration"), icon: Landmark }] : []),
      ...(q.data?.admin ? [{ to: "/admin/integrations", label: "Integrations", icon: Activity }] : []),
      ...(q.data?.admin ? [{ to: "/admin/evaluation", label: "Evaluation", icon: BarChart3 }] : []),
      ...(q.data?.audit ? [{ to: "/audit", label: label("Audit review"), icon: ShieldCheck }] : []),
    ] },
  ];
  const links = sections.flatMap((group) => group.items);
  const commandLinks = links.filter(item => item.label.toLowerCase().includes(command.trim().toLowerCase()));
  const title = links.find(item => item.to === location.pathname)?.label ?? "Case details";
  return (
    <div className="workspace">
      <aside className={menuOpen ? "officer-sidebar is-open" : "officer-sidebar"} id="officer-sidebar">
        <Link className="brand" to="/">
          <span className="product-mark"><Landmark /></span>
          Samadhan AI
        </Link>
        <nav aria-label="Officer navigation">
          {sections.filter(group => group.items.length).map(group => <div key={group.title} className="officer-nav-group">
            <p>{group.title}</p>
            {group.items.map(({ to, icon: Icon, label: itemLabel }) => <NavLink to={to} end key={to}><Icon />{itemLabel}</NavLink>)}
          </div>)}
        </nav>
        <div className="officer-account">
          <span className="officer-avatar">{session.get()?.display_name.trim().charAt(0).toUpperCase()}</span>
          <div><strong>{session.get()?.display_name}</strong><small>Officer workspace</small></div>
          <button className="icon-button" type="button" title={t("Sign out", "साइन आउट", "साइन आउट")}
            aria-label={t("Sign out", "साइन आउट", "साइन आउट")} onClick={() => session.logout()}><LogOut /></button>
        </div>
      </aside>
      <div className="content">
        <header>
          <div className="officer-crumb">
            <button className="icon-button officer-menu-toggle" type="button" aria-label="Officer navigation"
              aria-expanded={menuOpen} aria-controls="officer-sidebar" onClick={() => setMenu(menuOpen ? "" : location.key)}>{menuOpen ? <X /> : <Menu />}</button>
            <span>Officer workspace</span><b>/</b><strong>{title}</strong>
          </div>
          <div className="officer-tools">
            {dep && <button type="button" className="command-trigger" onClick={openSearch} aria-label="Search workspace">
              <Search size={16} /><span>Search workspace</span><kbd>Ctrl K</kbd>
            </button>}
            {controls}
          </div>
        </header>
        <dialog className="command-dialog" ref={dialog} aria-label="Search workspace" onClose={() => setCommand("")}>
          <form onSubmit={(e) => {
            e.preventDefault();
            if (dep && command.trim()) {
              dialog.current?.close();
              nav("/officer/grievances?reference=" + encodeURIComponent(command.trim()));
            }
          }}>
            <label>Search pages or enter a tracking reference<input value={command} onChange={(e) => setCommand(e.target.value)} /></label>
            {command.trim() && dep && <Button type="submit" variant="primary"><Search size={15}/>Find grievance</Button>}
          </form>
          <ul>{commandLinks.map(item => <li key={item.to}><Link to={item.to} onClick={() => dialog.current?.close()}>{item.label}</Link></li>)}</ul>
          <Button type="button" variant="ghost" onClick={() => dialog.current?.close()}>Close</Button>
        </dialog>
        <main id="main" tabIndex={-1}>
          <Notice error={q.error} />
          {q.isPending ? (
            "Loading workspace…"
          ) : (
            <>
              {dep ? (
                location.pathname === "/officer/grievances" ? (
                  <p className="muted" role="status">
                    Showing all grievances across your authorized departments.
                  </p>
                ) : (
                  <div className="scope-wrap">
                    <label className="scope">
                      {label("Department")}
                      <select
                        value={dep.id}
                        onChange={(e) => {
                          setDepartment(e.target.value);
                          if (location.pathname.includes("/cases/") || location.pathname.includes("/grievances/")) nav("/officer/grievances");
                        }}
                      >
                        {q.data?.departments.map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.name}
                          </option>
                        ))}
                      </select>
                    </label>
                    {(q.data?.departments.length ?? 0) === 1 && !q.data?.admin && (
                      <p className="muted" role="status">
                        Your role is restricted to this assigned department.
                      </p>
                    )}
                  </div>
                )
              ) : (
                !q.error && (
                  <p className="empty" role="status">
                    No departments are assigned to your account. Contact an administrator for department access.
                  </p>
                )
              )}
              {dep && import.meta.env.VITE_LIVE_POLICY==="true" && <LiveInbox open={(department,id)=>{
                setDepartment(department);
                nav(id?"/cases/"+id:"/officer/assigned");
              }}/>}
              <Routes>
                <Route
                  path="/"
                  element={
                    dep ? (
                      <><Queue key={dep.id} dep={dep.id} overview />{import.meta.env.VITE_NATIVE_FIXTURE_PILOT === "true" && <><PilotIntake /><SemanticPilot /></>}</>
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
                    element={(() => {
                      const caseDepId = new URLSearchParams(location.search).get("dep") ?? dep.id;
                      const caseDep = q.data?.departments.find((d) => d.id === caseDepId) ?? dep;
                      return (
                        <CasePage
                          key={caseDep.id}
                          dep={caseDep.id}
                          departmentName={caseDep.name}
                          manage={caseDep.assign}
                          audit={q.data?.audit}
                          onSwitchDepartment={(targetDep) => {
                            if (q.data?.departments.some((d) => d.id === targetDep)) {
                              setDepartment(targetDep);
                              nav(location.pathname + "?dep=" + targetDep, { replace: true });
                            }
                          }}
                        />
                      );
                    })()}
                  />
                )}{" "}
                {dep && <Route path="/workflow" element={<Workflow key={dep.id} dep={dep.id} />} />}{" "}
                {q.data?.admin && (
                  <Route
                    path="/admin"
                    element={<Admin key="admin" audit={false} />}
                  />
                )}
                {q.data?.admin && (
                  <>
                    <Route path="/admin/dashboard" element={<Admin key="admin-dashboard" audit={false} />} />
                    <Route path="/admin/departments" element={<Admin key="admin-departments" audit={false} initial="departments" />} />
                    <Route path="/admin/categories" element={<Admin key="admin-categories" audit={false} initial="categories" />} />
                    <Route path="/admin/users" element={<Admin key="admin-users" audit={false} initial="users" />} />
                    <Route path="/admin/integrations" element={<IntegrationManagement />} />
                    <Route path="/admin/evaluation" element={<EvaluationDashboard />} />
                  </>
                )}
                {dep && <>
                  <Route path="/officer/dashboard" element={<Queue key="overview-all" dep={dep.id} overview allDepartments />} />
                  <Route path="/officer/grievances" element={<Queue key={"all" + location.search} dep={dep.id} allDepartments reference={new URLSearchParams(location.search).get("reference") ?? ""} />} />
                  <Route path="/officer/assigned" element={<>
                    <Queue key={dep.id + "assigned"} dep={dep.id} view="assigned" />
                    {import.meta.env.VITE_PHASE10_LAB === "true" && <MyDepartmentTasks key={dep.id} dep={dep.id} />}
                  </>} />
                  <Route path="/officer/reviews" element={<Queue key={dep.id + "reviews"} dep={dep.id} view="reviews" />} />
                  <Route path="/officer/grievances/:id" element={(() => {
                    const caseDepId = new URLSearchParams(location.search).get("dep") ?? dep.id;
                    const caseDep = q.data?.departments.find((d) => d.id === caseDepId) ?? dep;
                    return (
                      <CasePage
                        key={caseDep.id}
                        dep={caseDep.id}
                        departmentName={caseDep.name}
                        manage={caseDep.assign}
                        audit={q.data?.audit}
                        onSwitchDepartment={(targetDep) => {
                          if (q.data?.departments.some((d) => d.id === targetDep)) {
                            setDepartment(targetDep);
                            nav(location.pathname + "?dep=" + targetDep, { replace: true });
                          }
                        }}
                      />
                    );
                  })()} />
                  <Route path="/officer/sla" element={<SlaBoard key={dep.id} dep={dep.id} />} />
                  <Route path="/officer/escalations" element={<Queue key={dep.id + "escalations"} dep={dep.id} view="escalations" />} />
                  <Route path="/officer/incidents" element={<CaseExplorer key={dep.id + "incidents"} dep={dep.id} view="incidents" />} />
                  <Route path="/officer/work-orders" element={<CaseExplorer key={dep.id + "work-orders"} dep={dep.id} view="work-orders" />} />
                  <Route path="/officer/knowledge" element={<CaseExplorer key={dep.id + "knowledge"} dep={dep.id} view="knowledge" />} />
                  <Route path="/officer/analytics" element={<Analytics dep={dep.id}/>} />
                  <Route path="/officer/agents" element={<Workflow key={dep.id} dep={dep.id}/>} />
                </>}
                {q.data?.audit && (
                  <Route path="/audit" element={<Admin key="audit" audit />} />
                )}
                {q.data?.audit && <Route path="/admin/audit-logs" element={<Admin key="admin-audit" audit />} />}
                {dep && <Route path="/analytics" element={<Analytics dep={dep.id}/>}/>}
                {q.data?.admin && q.data.audit && import.meta.env.VITE_LIVE_POLICY==="true" && <Route path="/policy" element={<LivePolicy/>}/>}
                {q.data?.admin && q.data.audit && <Route path="/intake" element={<Intake/>}/>}
                {q.data?.admin && q.data.audit && <Route path="/intake/:id" element={<IntakeReview/>}/>}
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
  const [lang, setLanguage] = useState(() => localStorage.getItem("samadhan.officer.language") ?? "en"),
    [dark, setDark] = useState(isDarkTheme),
    user = useSyncExternalStore(session.subscribe, session.get);
  useEffect(() => {
    document.documentElement.lang = lang;
    localStorage.setItem("samadhan.officer.language", lang);
  }, [lang]);
  const controls = <div className="officer-preferences">
    <label className="lang">
      <Globe size={15} />
      <select aria-label="Language" value={lang} onChange={(e) => setLanguage(e.target.value)}>
        <option value="en">English</option><option value="hi">हिन्दी</option><option value="mr">मराठी</option>
      </select>
    </label>
    <button className="icon-button" type="button" aria-label="Dark theme" aria-pressed={dark}
      onClick={() => {setDarkTheme(!dark); setDark(!dark);}}>{dark ? <Sun /> : <Moon />}</button>
  </div>;
  return (
    <Language.Provider value={lang}>
      <a className="skip" href="#main">
        {lang === "hi" ? "मुख्य भाग पर जाएँ" : lang === "mr" ? "मुख्य मजकुरावर जा" : "Skip to content"}
      </a>
      {user ? <Desk key={user.id} controls={controls} /> : <><div className="login-preferences">{controls}</div><Login /></>}
    </Language.Provider>
  );
}
