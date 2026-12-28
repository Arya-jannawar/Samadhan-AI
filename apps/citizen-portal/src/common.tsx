import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, AlertCircle } from "lucide-react";
import { ApiError } from "./api";
import { useLang } from "./i18n";

export function Notice({
  error,
  login = false,
}: {
  error: unknown;
  login?: boolean;
}) {
  const { t } = useLang();
  if (!error) return null;
  const code = error instanceof ApiError ? error.status : 0;
  return (
    <p
      role="alert"
      className="mt-3 flex items-start gap-2 rounded-[var(--radius-gov)] border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-900"
    >
      <AlertCircle size={18} className="mt-0.5 shrink-0" />
      {t(
        code === 401
          ? login
            ? "invalidLogin"
            : "unauth"
          : code === 404 || code === 403
            ? "hidden"
            : code === 409
              ? "stale"
              : code === 422
                ? "required"
                : "error",
      )}
    </p>
  );
}

export function useAction() {
  const busy = useRef(false);
  const [pending, set] = useState(false),
    [error, setError] = useState<unknown>(null);
  async function act(fn: () => Promise<void>) {
    if (busy.current) return;
    busy.current = true;
    set(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e);
    } finally {
      busy.current = false;
      set(false);
    }
  }
  return { act, pending, error, setError };
}

export function Panel({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="gov-card overflow-hidden">
      <div className="border-b border-gov-border bg-gov-sky/50 px-6 py-4">
        <h2 className="text-lg font-bold tracking-tight text-gov-navy">
          {title}
        </h2>
      </div>
      <div className="space-y-3 px-5 py-4">{children}</div>
    </section>
  );
}

export function Frame({
  title,
  children,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  wide?: boolean;
}) {
  const { t } = useLang();
  return (
    <div className={`gov-container space-y-6 py-8 pb-16 ${wide ? "max-w-[1480px]" : "lg:max-w-4xl"}`}>
      <Link
        className="inline-flex items-center gap-2 text-sm font-semibold text-gov-blue hover:text-gov-navy"
        to="/dashboard"
      >
        <ArrowLeft size={16} />
        {t("back")}
      </Link>
      <h1 className="gov-section-title">{title}</h1>
      <div className="space-y-6">{children}</div>
    </div>
  );
}

export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <label className="mb-4 block">
      <span className="mb-1.5 block text-sm font-semibold text-gov-navy">
        {label}
      </span>
      {children}
    </label>
  );
}

export function submit(e: FormEvent, fn: () => void) {
  e.preventDefault();
  fn();
}
