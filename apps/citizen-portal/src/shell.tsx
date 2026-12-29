import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { ArrowUpRight, Bell, CircleHelp, Files, Globe2, House, Landmark, LogOut, Menu, Mic, Moon, ScanSearch, Settings, SquarePen, Sun, X } from "lucide-react";
import { isDarkTheme, setDarkTheme } from "../../../packages/ui/theme";
import { useLang } from "./i18n";
import { session } from "./api";
import { Button } from "./components/ui/button";
import type { Locale } from "./contracts";

export { Home } from "./landing";

export function Brand() {
  return (
    <Link className="product-brand" to="/">
      <span className="product-mark"><Landmark aria-hidden="true" /></span>
      <strong>Samadhan<span> AI</span></strong>
    </Link>
  );
}

export function Preferences() {
  const { tr, t, locale, setLocale } = useLang();
  const [dark, setDark] = useState(isDarkTheme);
  return (
    <div className="preference-tools">
      <label className="language">
        <Globe2 size={15} aria-hidden="true" />
        <select aria-label={t("language")} value={locale} onChange={(e) => setLocale(e.target.value as Locale)}>
          <option value="en">English</option><option value="hi">हिन्दी</option><option value="mr">मराठी</option>
        </select>
      </label>
      <button className="icon-button" type="button" aria-label={tr("Dark theme", "गहरा थीम", "गडद थीम")}
        aria-pressed={dark} onClick={() => { setDarkTheme(!dark); setDark(!dark); }}>
        {dark ? <Sun /> : <Moon />}
      </button>
    </div>
  );
}

const lab = import.meta.env.VITE_PHASE10_LAB === "true";

export function Shell() {
  const { t, tr } = useLang();
  const me = useSyncExternalStore(session.subscribe, session.get);
  const [menu, setMenu] = useState("");
  const loc = useLocation();
  const main = useRef<HTMLElement>(null);
  const workspace = me && !["/", "/login", "/register"].includes(loc.pathname);
  const open = menu === loc.key;
  useEffect(() => {
    if (loc.hash) {
      requestAnimationFrame(() => document.getElementById(loc.hash.slice(1))?.scrollIntoView());
    } else {
      window.scrollTo(0, 0);
      main.current?.focus({ preventScroll: true });
    }
  }, [loc]);

  const overview = tr("Overview", "अवलोकन", "आढावा");
  const records = tr("My grievances", "मेरी शिकायतें", "माझ्या तक्रारी");
  const report = tr("Report an issue", "समस्या दर्ज करें", "समस्या नोंदवा");
  const updates = tr("Notifications", "सूचनाएँ", "सूचना");
  const settings = tr("Settings", "सेटिंग्स", "सेटिंग्ज");
  const nav = [
    { to: "/dashboard", title: overview, Icon: House, mobile: true },
    { to: "/intake", title: report, Icon: SquarePen, mobile: true },
    { to: "/citizen/grievances", title: records, Icon: Files, mobile: true },
    ...(lab ? [{ to: "/citizen/voice", title: tr("Voice assistant", "वॉइस सहायक", "आवाज सहाय्यक"), Icon: Mic }] : []),
    { to: "/track", title: t("track"), Icon: ScanSearch },
    { to: "/citizen/notifications", title: updates, Icon: Bell, mobile: true },
    { to: "/citizen/settings", title: settings, Icon: Settings, mobile: true },
  ];
  const skip = <a className="skip-link" href="#content">{t("skip")}</a>;

  if (workspace && me) {
    const normalized = loc.pathname.replace(/^\/citizen\/(dashboard|chat|whatsapp)$/, (_, part: string) =>
      ({ dashboard: "/dashboard", chat: "/intake", whatsapp: "/whatsapp-sandbox" })[part] ?? loc.pathname);
    const current = loc.pathname.startsWith("/draft/") || normalized === "/whatsapp-sandbox" ? "/intake"
      : loc.pathname.startsWith("/track/") ? "/track"
      : normalized;
    const sidebar = (mobile: boolean) => nav.filter((item) => !mobile || item.mobile).map(({ to, title, Icon }) => (
      <Link key={to} to={to} aria-current={current === to ? "page" : undefined}
        className={`citizen-nav-link ${current === to ? "selected" : ""}`}>
        <Icon aria-hidden="true" /><span>{title}</span>
      </Link>
    ));
    return (
      <div className="citizen-workspace">
        {skip}
        <aside className="citizen-sidebar">
          <Brand />
          <div className="citizen-sidebar-label">{t("portal")}</div>
          <nav aria-label={t("menu")}>{sidebar(false)}</nav>
          <Link className="citizen-nav-link citizen-help" to="/#help"><CircleHelp />{t("help")}</Link>
          <div className="citizen-account">
            <span className="avatar">{me.display_name.trim().charAt(0).toUpperCase()}</span>
            <div><strong>{me.display_name}</strong><small>{me.email}</small></div>
            <button type="button" title={t("logout")} aria-label={t("logout")} className="icon-button" onClick={() => session.logout()}><LogOut /></button>
          </div>
        </aside>
        <div className="citizen-body">
          <header className="citizen-topbar">
            <span className="citizen-crumb">{t("portal")} <b>/</b> {nav.find(({ to }) => to === current)?.title ?? records}</span>
            <div className="citizen-mobile-brand"><Brand /></div>
            <Preferences />
          </header>
          <main id="content" ref={main} tabIndex={-1}><Outlet /></main>
        </div>
        <nav className="citizen-bottom" aria-label={t("menu")}>{sidebar(true)}</nav>
      </div>
    );
  }

  return (
    <div className="public-shell">
      {skip}
      <header className="public-header">
        <div className="public-wrap public-header-inner">
          <Brand />
          <nav id="public-menu" aria-label={t("menu")} className={open ? "is-open" : ""}>
            <Link to="/" aria-current={loc.pathname === "/" && !loc.hash ? "page" : undefined}>{t("home")}</Link>
            <Link to="/#how" aria-current={loc.hash === "#how" ? "location" : undefined}>{t("how")}</Link>
            <Link to="/#features" aria-current={loc.hash === "#features" ? "location" : undefined}>{tr("Channels", "माध्यम", "माध्यमे")}</Link>
            <Link to="/#departments" aria-current={loc.hash === "#departments" ? "location" : undefined}>{tr("Departments", "विभाग", "विभाग")}</Link>
            <NavLink to="/track">{t("track")}</NavLink>
            {!me && <Link className="mobile-register" to="/register">{t("register")}</Link>}
          </nav>
          <div className="public-actions">
            <Preferences />
            {me ? <Button asChild variant="secondary"><Link to="/dashboard">{t("dashboard")}</Link></Button>
              : <Link className="public-login" to="/login">{t("login")}</Link>}
            <Button asChild className="public-report"><Link to="/intake">{report}<ArrowUpRight size={15} /></Link></Button>
            <button className="icon-button public-menu-toggle" type="button" aria-controls="public-menu"
              aria-label={t("menu")} aria-expanded={open} onClick={() => setMenu(open ? "" : loc.key)}>
              {open ? <X /> : <Menu />}
            </button>
          </div>
        </div>
      </header>
      <main id="content" ref={main} tabIndex={-1}><Outlet /></main>
      <footer className="public-footer">
        <div className="public-wrap">
          <Brand />
          <p>{tr("Demonstration platform using synthetic government data.", "कृत्रिम सरकारी डेटा वाला प्रदर्शन मंच।", "कृत्रिम सरकारी डेटा वापरणारे प्रात्यक्षिक व्यासपीठ.")}</p>
          <nav aria-label={tr("Footer", "फ़ुटर", "तळटीप")}><Link to="/#how">{t("how")}</Link><Link to="/#help">{t("help")}</Link></nav>
        </div>
      </footer>
    </div>
  );
}
