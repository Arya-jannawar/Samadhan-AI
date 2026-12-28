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

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  [
    "rounded-[var(--radius-gov)] px-3 py-2 text-sm font-semibold transition-colors",
    isActive
      ? "bg-gov-sky text-gov-navy"
      : "text-slate-700 hover:bg-slate-100 hover:text-gov-navy",
  ].join(" ");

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
    <div className="flex min-h-dvh flex-col">
      <a
        className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded focus:bg-white focus:px-4 focus:py-2 focus:shadow-lg"
        href="#content"
      >
        {t("skip")}
      </a>
      <div className="bg-gov-navy text-slate-100">
        <div className="gov-container flex min-h-8 items-center justify-between text-xs font-medium">
          <span className="flex items-center gap-2">
            <Landmark size={14} className="text-amber-300/90" />
            {t("prototype")}
          </span>
          <Link
            className="flex items-center gap-1.5 hover:text-white"
            to="/#help"
          >
            <Accessibility size={15} />
            {t("help")}
          </Link>
        </div>
      </div>
      <header className="sticky top-0 z-40 border-b border-gov-border bg-white shadow-sm">
        <div className="gov-container flex min-h-[4.5rem] items-center justify-between gap-4">
          <Link className="flex shrink-0 items-center gap-3" to="/">
            <span className="flex h-11 w-11 items-center justify-center rounded-lg bg-gov-blue text-white shadow-sm">
              <MessagesSquare strokeWidth={2} size={24} />
            </span>
            <span className="leading-tight">
              <strong className="block font-display text-lg font-semibold tracking-tight text-gov-navy">
                Samadhan <span className="text-gov-blue">AI</span>
              </strong>
              <small className="text-[0.65rem] font-bold tracking-[0.14em] text-gov-muted uppercase">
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
            <NavLink to="/" end className={navLinkClass}>
              {t("home")}
            </NavLink>
            <Link className={navLinkClass({ isActive: false })} to="/#how">
              {t("how")}
            </Link>
            <Link className={navLinkClass({ isActive: false })} to="/track">
              {t("track")}
            </Link>
          </nav>
          <div className="flex items-center gap-2 sm:gap-3">
            <label className="relative hidden items-center gap-1 sm:flex">
              <Globe2 size={16} className="text-gov-muted" />
              <select
                aria-label={t("language")}
                className="w-auto min-w-[6.5rem] cursor-pointer border-0 bg-transparent py-1 pr-6 text-sm font-semibold text-gov-navy shadow-none focus:ring-0"
                value={locale}
                onChange={(e) => setLocale(e.target.value as Locale)}
              >
                <option value="en">English</option>
                <option value="hi">हिन्दी</option>
                <option value="mr">मराठी</option>
              </select>
              <ChevronDown
                size={13}
                className="pointer-events-none absolute right-0 text-gov-muted"
              />
            </label>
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
              <Button asChild>
                <Link to="/login">
                  <LogIn size={16} />
                  {t("login")}
                </Link>
              </Button>
            )}
            <button
              type="button"
              className="inline-flex rounded-[var(--radius-gov)] border border-gov-border p-2 text-gov-navy lg:hidden"
              aria-label={t("menu")}
              aria-expanded={open}
              onClick={() => setOpen(!open)}
            >
              {open ? <X size={22} /> : <Menu size={22} />}
            </button>
          </div>
        </div>
      </header>
      <main id="content" ref={main} tabIndex={-1} className="flex-1 outline-none">
        <Outlet />
      </main>
      <footer className="mt-auto border-t-4 border-gov-accent bg-gov-navy text-slate-200">
        <div className="gov-container flex flex-wrap items-center justify-between gap-3 py-6 text-sm">
          <div>
            <strong className="block font-display text-base text-white">
              Samadhan AI
            </strong>
            <span className="text-slate-400">{t("prototype")}</span>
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
    <section className="relative overflow-hidden border-b border-gov-border bg-gradient-to-br from-gov-sky via-white to-slate-50">
      <div className="absolute inset-0 bg-[linear-gradient(90deg,transparent_0%,rgba(26,68,128,0.04)_50%,transparent_100%)]" />
      <div className="gov-container relative grid items-center gap-10 py-12 lg:grid-cols-2 lg:py-16">
        <div className="space-y-6">
          <p className="gov-eyebrow flex items-center gap-2">
            <span className="h-px w-8 bg-gov-tricolor" />
            {t("eyebrow")}
          </p>
          <h1 className="font-display text-4xl leading-tight font-semibold text-gov-navy sm:text-5xl">
            {t("hero1")}
            <br />
            <em className="text-gov-blue not-italic">{t("hero2")}</em>
          </h1>
          <p className="max-w-lg text-lg text-gov-muted">{t("intro")}</p>
          <div className="flex flex-wrap gap-3">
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
        <div className="overflow-hidden rounded-xl border border-gov-border shadow-lg ring-1 ring-black/5">
          <img
            className="h-auto w-full object-cover"
            src="/neighborhood.png"
            alt=""
            width="1536"
            height="1024"
            fetchPriority="high"
          />
        </div>
      </div>
    </section>
    <section className="border-b border-gov-border bg-white py-10">
      <div className="gov-container grid gap-6 md:grid-cols-3">
        {(
          [
            [ShieldCheck, "private", "privateBody"],
            [UserRoundCheck, "human", "humanBody"],
            [Languages, "languages", "languagesBody"],
          ] as const
        ).map(([Icon, title, body]) => (
          <div
            key={title}
            className="flex gap-4 rounded-lg border border-gov-border bg-slate-50/50 p-5"
          >
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-gov-blue/10 text-gov-blue">
              <Icon size={24} />
            </div>
            <div>
              <h2 className="font-semibold text-gov-navy">{t(title)}</h2>
              <p className="mt-1 text-sm text-gov-muted">{t(body)}</p>
            </div>
          </div>
        ))}
      </div>
    </section>
    <section id="how" className="gov-container py-14">
      <h2 className="gov-section-title">{t("how")}</h2>
      <p className="mt-2 max-w-2xl text-gov-muted">{t("guide")}</p>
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
            className="gov-card relative p-6 pt-8 before:absolute before:top-0 before:right-4 before:left-4 before:h-1 before:rounded-full before:bg-gradient-to-r before:from-gov-tricolor before:via-white before:to-gov-accent"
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