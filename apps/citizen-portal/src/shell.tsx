import { useState, useEffect, useRef, useSyncExternalStore } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import {
  UserRound,
  Landmark,
  Accessibility,
  Globe2,
  Menu,
  X,
  ShieldCheck,
  UserRoundCheck,
  Languages,
  FilePenLine,
  ScanSearch,
  ClipboardCheck,
  Route,
} from "lucide-react";
import { useLang } from "./i18n";
import { session } from "./api";
import { Button } from "./components/ui/button";
import type { Locale } from "./contracts";

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  isActive ? "nav-item current" : "nav-item";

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
  }, [loc.pathname, loc.hash, loc.key]);
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded focus:bg-white focus:px-4 focus:py-2 focus:shadow-lg"
        href="#content"
      >
        {t("skip")}
      </a>
      <div className="utility">
        <div className="gov-container flex min-h-11 items-center justify-between gap-2 text-[13px] font-medium">
          <span className="flex items-center gap-2">
            <span className="flag" aria-hidden="true" />
            {t("prototype")}
          </span>
          <div className="flex items-center gap-5">
            <Link className="hidden items-center gap-2 hover:underline sm:flex" to="/#help">
              <Accessibility size={16} />{t("help")}
            </Link>
            <label className="language">
              <Globe2 size={15} />
              <select aria-label={t("language")} value={locale}
                onChange={(e) => setLocale(e.target.value as Locale)}>
                <option value="en">English</option>
                <option value="hi">हिन्दी</option>
                <option value="mr">मराठी</option>
              </select>
            </label>
          </div>
        </div>
      </div>
      <header className="sticky top-0 z-40 border-b border-gov-border bg-white">
        <div className="gov-container flex min-h-20 items-center justify-between gap-3 lg:gap-10">
          <Link className="mr-auto flex shrink-0 items-center gap-2.5" to="/">
            <span className="brand-mark"><Landmark size={27} strokeWidth={1.8} /></span>
            <span className="leading-tight">
              <strong className="block text-lg font-extrabold tracking-tight text-gov-navy sm:text-2xl">
                Samadhan <span className="text-gov-blue">AI</span>
              </strong>
              <small className="block text-[10px] font-bold tracking-[.19em] text-gov-muted uppercase">
                {t("portal")}
              </small>
            </span>
          </Link>
          <nav
            aria-label={t("menu")}
            className={[
              "max-lg:absolute max-lg:top-full max-lg:right-0 max-lg:left-0 max-lg:border-b max-lg:border-gov-border max-lg:bg-white max-lg:px-4 max-lg:py-3",
              open ? "max-lg:flex max-lg:flex-col max-lg:gap-1" : "max-lg:hidden",
              "lg:flex lg:items-center lg:gap-1",
            ].join(" ")}
          >
            <NavLink to="/" end className={navLinkClass({ isActive: loc.pathname === "/" && !loc.hash })}>
              {t("home")}
            </NavLink>
            <Link className={navLinkClass({ isActive: loc.hash === "#how" })} to="/#how">
              {t("how")}
            </Link>
            <NavLink className={navLinkClass} to="/track">
              {t("track")}
            </NavLink>
            <Link className="nav-item sm:hidden" to="/#help">{t("help")}</Link>
            {me && <Link className="nav-item sm:hidden" to="/dashboard">{t("dashboard")}</Link>}
          </nav>
          <div className="account flex items-center gap-2 sm:gap-3">
            {me ? (
              <>
                <Link
                  className="hidden text-sm font-semibold text-gov-blue hover:text-gov-navy sm:inline"
                  to="/dashboard"
                >
                  {t("dashboard")}
                </Link>
                <Button variant="secondary" onClick={() => session.logout()}>
                  {t("logout")}
                </Button>
              </>
            ) : (
              <><Link className="signup-link" to="/register">{t("register")}</Link>
              <Button asChild>
                <Link to="/login">
                  <UserRound size={17} />
                  {t("login")}
                </Link>
              </Button></>
            )}
            <Button variant="secondary"
              type="button"
              className="inline-flex rounded-[var(--radius-gov)] border border-gov-border p-2 text-gov-navy lg:hidden"
              aria-label={t("menu")}
              aria-expanded={open}
              onClick={() => setOpen(!open)}
            >
              {open ? <X size={22} /> : <Menu size={22} />}
            </Button>
          </div>
        </div>
      </header>
      <main id="content" ref={main} tabIndex={-1} className="flex-1 outline-none">
        <Outlet />
      </main>
      <footer className="mt-auto bg-gov-navy text-slate-200">
        <div className="gov-container flex flex-wrap items-center justify-between gap-3 py-6 text-sm">
          <div>
            <strong className="block font-display text-base text-white">
              Samadhan AI
            </strong>
            <span className="text-slate-300">{t("prototype")}</span>
          </div>
          <Link className="font-semibold text-amber-200/90 hover:text-white" to="/#help">
            {t("help")}
          </Link>
        </div>
      </footer>
    </div>
  );
}

export function Home() {
  const { t } = useLang();
  return (
  <>
    <section className="hero">
      <div className="gov-container">
        <div className="hero-copy">
          <p className="gov-eyebrow flex items-center gap-3">
            <span className="h-0.5 w-9 bg-gov-accent" />
            {t("eyebrow")}
          </p>
          <h1 className="font-display text-gov-navy">
            {t("hero1")}
            <br />
            <em className="text-gov-blue">{t("hero2")}</em>
          </h1>
          <p className="intro">{t("intro")}</p>
          <div className="hero-actions flex flex-wrap gap-3">
            <Button asChild>
              <Link to="/intake">
                <FilePenLine size={18} />
                {t("submit")}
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
        <img className="town" src="/neighborhood.png" alt="" width="1536" height="1024" fetchPriority="high" />
      </div>
    </section>
    <section className="benefits border-y border-gov-border bg-white">
      <div className="gov-container grid md:grid-cols-3">
        {(
          [
            [ShieldCheck, "private", "privateBody"],
            [UserRoundCheck, "human", "humanBody"],
            [Languages, "languages", "languagesBody"],
          ] as const
        ).map(([Icon, title, body]) => (
          <div
            key={title}
            className="benefit flex gap-4"
          >
            <div className="benefit-icon">
              <Icon size={24} />
            </div>
            <div>
              <h2 className="text-lg font-bold text-gov-navy">{t(title)}</h2>
              <p className="mt-1 text-sm text-gov-muted">{t(body)}</p>
            </div>
          </div>
        ))}
      </div>
    </section>
    <section id="how" className="gov-container py-16 text-center">
      <h2 className="gov-section-title">{t("how")}</h2>
      <p className="mx-auto mt-2 max-w-2xl text-gov-muted">{t("guide")}</p>
      <div className="mt-8 grid gap-6 md:grid-cols-3">
        {(
          [
            [FilePenLine, "describe", "describeBody"],
            [ClipboardCheck, "review", "reviewBody"],
            [Route, "follow", "followBody"],
          ] as const
        ).map(([Icon, title, body], i) => (
          <article
            key={title}
            className="gov-card p-6 text-left"
          >
            <div className="mb-4 flex items-center justify-between">
              <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-gov-sky text-gov-blue">
                <Icon size={22} />
              </span>
              <b className="font-display text-2xl text-slate-300">0{i + 1}</b>
            </div>
            <h3 className="text-lg font-bold text-gov-navy">{t(title)}</h3>
            <p className="mt-2 text-sm text-gov-muted">{t(body)}</p>
          </article>
        ))}
      </div>
    </section>
    <aside
      id="help"
      className="gov-container mb-14 flex gap-4 rounded-lg border border-gov-border bg-gov-sky/40 p-6"
    >
      <Accessibility className="shrink-0 text-gov-blue" size={28} />
      <div>
        <h2 className="font-semibold text-gov-navy">{t("help")}</h2>
        <p className="mt-1 text-sm text-gov-muted">{t("helpBody")}</p>
      </div>
    </aside>
  </>
  );
}