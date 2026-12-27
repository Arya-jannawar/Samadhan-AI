import { useState, useEffect, useRef, useSyncExternalStore } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import {
  MessagesSquare,
  Landmark,
  Accessibility,
  Globe2,
  LogIn,
  Menu,
  X,
  ShieldCheck,
  UserRoundCheck,
  Languages,
  ArrowRight,
  FilePenLine,
  ScanSearch,
  ClipboardCheck,
  Route,
  ChevronDown,
} from "lucide-react";
import { useLang } from "./i18n";
import { session } from "./api";
import { Button } from "./components/ui/button";
import type { Locale } from "./contracts";
export function Shell() {
  const { t, locale, setLocale } = useLang(),
    me = useSyncExternalStore(session.subscribe, session.get),
    [open, setOpen] = useState(false),
    loc = useLocation(),
    main = useRef<HTMLElement>(null);
  useEffect(() => {
    setOpen(false);
    if (loc.hash) {
      requestAnimationFrame(() =>
        document.getElementById(loc.hash.slice(1))?.scrollIntoView(),
      );
    } else {
      window.scrollTo(0, 0);
      main.current?.focus({ preventScroll: true });
    }
  }, [loc.pathname, loc.hash]);
  return (
    <>
      <a className="skip" href="#content">
        {t("skip")}
      </a>
      <div className="utility">
        <div className="wrap">
          <span>
            <Landmark size={14} />
            {t("prototype")}
          </span>
          <Link to="/#help">
            <Accessibility size={15} />
            {t("help")}
          </Link>
        </div>
      </div>
      <header>
        <div className="wrap nav">
          <Link className="brand" to="/">
            <b className="brand-icon">
              <MessagesSquare strokeWidth={2} size={26} />
            </b>
            <span>
              <strong>
                Samadhan<span> AI</span>
              </strong>
              <small>{t("portal")}</small>
            </span>
          </Link>
          <nav aria-label={t("menu")} className={open ? "open" : ""}>
            <NavLink to="/" end>
              {t("home")}
            </NavLink>
            <Link to="/#how">{t("how")}</Link>
            <Link to="/track">{t("track")}</Link>
          </nav>
          <div className="nav-actions">
            <label className="select-language">
              <Globe2 size={16} />
              <select
                aria-label={t("language")}
                value={locale}
                onChange={(e) => setLocale(e.target.value as Locale)}
              >
                <option value="en">English</option>
                <option value="hi">हिन्दी</option>
                <option value="mr">मराठी</option>
              </select>
              <ChevronDown size={13} />
            </label>
            {me ? (
              <>
                <Link className="desk-dashboard" to="/dashboard">
                  {t("dashboard")}
                </Link>
                <Button variant="secondary" onClick={() => session.logout()}>
                  {t("logout")}
                </Button>
              </>
            ) : (
              <Button asChild>
                <Link to="/login">
                  <LogIn size={16} />
                  {t("login")}
                </Link>
              </Button>
            )}
            <button
              className="mobile-menu"
              aria-label={t("menu")}
              aria-expanded={open}
              onClick={() => setOpen(!open)}
            >
              {open ? <X /> : <Menu />}
            </button>
          </div>
        </div>
      </header>
      <main id="content" ref={main} tabIndex={-1}>
        <Outlet />
      </main>
      <footer>
        <div className="wrap">
          <strong>Samadhan AI</strong>
          <span>{t("prototype")}</span>
          <Link to="/#help">{t("help")}</Link>
        </div>
      </footer>
    </>
  );
}
export function Home() {
  const { t } = useLang();
  return (
    <>
      <section className="hero">
        <div className="wrap hero-grid">
          <div className="hero-copy">
            <div className="eyebrow">
              <span />
              {t("eyebrow")}
            </div>
            <h1>
              {t("hero1")}
              <br />
              <em>{t("hero2")}</em>
            </h1>
            <p>{t("intro")}</p>
            <div className="actions">
              <Button asChild>
                <Link to="/intake">
                  <FilePenLine size={18} />
                  {t("submit")}
                  <ArrowRight size={17} />
                </Link>
              </Button>
              <Button asChild variant="secondary">
                <Link to="/track">
                  <ScanSearch size={18} />
                  {t("track")}
                </Link>
              </Button>
            </div>
          </div>
          <div className="art">
            <img
              src="/neighborhood.png"
              alt=""
              width="1536"
              height="1024"
              fetchPriority="high"
            />
          </div>
        </div>
      </section>
      <section className="trust">
        <div className="wrap trust-grid">
          {(
            [
              [ShieldCheck, "private", "privateBody"],
              [UserRoundCheck, "human", "humanBody"],
              [Languages, "languages", "languagesBody"],
            ] as const
          ).map(([Icon, title, body]) => (
            <div key={title}>
              <Icon size={24} />
              <div>
                <h2>{t(title)}</h2>
                <p>{t(body)}</p>
              </div>
            </div>
          ))}
        </div>
      </section>
      <section id="how" className="wrap how">
        <h2>{t("how")}</h2>
        <p>{t("guide")}</p>
        <div className="steps">
          {(
            [
              [FilePenLine, "describe", "describeBody"],
              [ClipboardCheck, "review", "reviewBody"],
              [Route, "follow", "followBody"],
            ] as const
          ).map(([Icon, title, body], i) => (
            <article key={title}>
              <div className="step-head">
                <span>
                  <Icon size={22} />
                </span>
                <b>0{i + 1}</b>
              </div>
              <h3>{t(title)}</h3>
              <p>{t(body)}</p>
            </article>
          ))}
        </div>
      </section>
      <aside id="help" className="wrap help">
        <Accessibility />
        <div>
          <h2>{t("help")}</h2>
          <p>{t("helpBody")}</p>
        </div>
      </aside>
    </>
  );
}
