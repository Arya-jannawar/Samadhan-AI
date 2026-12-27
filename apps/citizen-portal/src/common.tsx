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
    <p role="alert" className="notice">
      <AlertCircle size={18} />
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
    <section className="panel">
      <h2>{title}</h2>
      {children}
    </section>
  );
}
export function Frame({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  const { t } = useLang();
  return (
    <div className="wrap inner">
      <Link className="back" to="/dashboard">
        <ArrowLeft size={16} />
        {t("back")}
      </Link>
      <h1>{title}</h1>
      {children}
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
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}
export function submit(e: FormEvent, fn: () => void) {
  e.preventDefault();
  fn();
}
