import { Button } from "./components/ui/button";
import { labels } from "./labels";
import {
  createContext,
  useContext,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { api, ApiError, cache } from "./api";
export const Language = createContext("en");
export function useText() {
  const lang = useContext(Language);
  return (en: string, hi: string, mr: string) =>
    lang === "hi" ? hi : lang === "mr" ? mr : en;
}
export function useLabel() {
  const lang = useContext(Language);
  return (key: string) =>
    lang === "en" ? key : (labels[key]?.[lang === "hi" ? 0 : 1] ?? key);
}
export function useRead<T>(path: string, schema: z.ZodType<T>, enabled = true) {
  const result = useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => api(path, schema, { signal }),
    enabled,
  });
  return { ...result, data: result.isError ? undefined : result.data };
}
export function useAction() {
  const lock = useRef(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState<unknown>(),
    [uncertain, setUncertain] = useState(false);
  async function act(fn: () => Promise<void>) {
    if (lock.current || uncertain) return;
    lock.current = true;
    setBusy(true);
    setError(null);
    try {
      await fn();
      await cache.invalidateQueries();
    } catch (e) {
      setError(e);
      if (e instanceof ApiError && (e.status === 0 || e.status >= 500))
        setUncertain(true);
      await cache.invalidateQueries();
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return { act, busy, error, uncertain };
}
export function Notice({ error }: { error: unknown }) {
  if (!error) return null;
  const s = error instanceof ApiError ? error.status : 0;
  const apiErr = error instanceof ApiError ? error : null;
  return (
    <p role="alert" className="notice">
      {s === 409
        ? apiErr?.code === "department_tasks_incomplete" && apiErr.detail
          ? apiErr.detail
          : "The case changed. Review the current record before deciding."
        : s === 403 || s === 404
          ? "Unavailable for this account or scope."
          : s === 401
            ? "Please sign in again."
            : "Request unavailable. Check the saved record before retrying."}
    </p>
  );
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
export function Pager({
  page,
  set,
  more,
}: {
  page: number;
  set: (n: number) => void;
  more: boolean;
}) {
  const label = useLabel();
  return (
    <div className="pager">
      <Button disabled={!page} onClick={() => set(page - 1)}>
        {label("Previous")}
      </Button>
      <span>Page {page + 1}</span>
      <Button disabled={!more || page >= 499} onClick={() => set(page + 1)}>
        {label("Next")}
      </Button>
    </div>
  );
}
export function stamp(s: string | null, lang = "en") {
  return s
    ? new Date(/Z$|[+-]\d\d:\d\d$/.test(s) ? s : s + "Z").toLocaleString(
        lang + "-IN",
      )
    : "—";
}
export const pretty = (s: string) => s.replaceAll("_", " ");
