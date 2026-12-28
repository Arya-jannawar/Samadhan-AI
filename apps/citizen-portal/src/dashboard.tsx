import { PilotSpeech } from "./pilotSpeech";
import { Resolutions } from "./resolutions";
import { useState, useSyncExternalStore } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { FilePenLine, Search, ArrowRight, FolderOpen, Inbox } from "lucide-react";
import { api, session } from "./api";
import { draft, grievance, event } from "./contracts";
import { useLang } from "./i18n";
import { Button } from "./components/ui/button";
import { Field, Frame, Notice, Panel, submit, useAction } from "./common";

const size = 10;

function Pager({
  page,
  set,
  more,
}: {
  page: number;
  set: (p: number) => void;
  more: boolean;
}) {
  const { t } = useLang();
  return (
    <div className="mt-4 flex items-center justify-end gap-2 border-t border-gov-border pt-3">
      <Button variant="quiet" disabled={!page} onClick={() => set(page - 1)}>
        {t("prev")}
      </Button>
      <span className="min-w-[2rem] text-center text-sm font-semibold text-gov-muted">
        {page + 1}
      </span>
      <Button
        variant="quiet"
        disabled={!more || page >= 999}
        onClick={() => set(page + 1)}
      >
        {t("next")}
      </Button>
    </div>
  );
}

function Listing({ drafts }: { drafts: boolean }) {
  const { t, label, date } = useLang(),
    [page, set] = useState(0);
  const endpoint = drafts ? "/grievance-drafts" : "/grievances";
  const q = useQuery({
    queryKey: [endpoint, page],
    queryFn: ({ signal }) =>
      drafts
        ? api(endpoint + "?limit=10&offset=" + page * size, draft.array(), {
            signal,
          }).then((rows) =>
            rows.map((x) => ({
              id: x.id,
              title: x.complaint_text,
              state: x.state,
              date: x.updated_at,
            })),
          )
        : api(endpoint + "?limit=10&offset=" + page * size, grievance.array(), {
            signal,
          }).then((rows) =>
            rows.map((x) => ({
              id: x.id,
              title: x.reference,
              state: x.status,
              date: x.created_at,
            })),
          ),
  });
  const Icon = drafts ? FolderOpen : Inbox;
  return (
    <Panel title={t(drafts ? "drafts" : "cases")}>
      {q.isPending && (
        <p role="status" className="text-sm text-gov-muted">
          {t("loading")}
        </p>
      )}
      <Notice error={q.error} />
      {q.isError && <Button onClick={() => q.refetch()}>{t("retry")}</Button>}
      {q.data?.length === 0 && (
        <p className="flex flex-col items-center gap-3 py-10 text-center text-sm text-gov-muted">
          <span className="rounded-full bg-gov-sky p-4 text-gov-blue">
            <Icon size={26} />
          </span>
          {t("empty")}
        </p>
      )}
      <ul className="divide-y divide-gov-border">
        {q.data?.map((x) => (
          <li key={x.id}>
            <Link
              className="group flex items-center gap-3 py-3.5 transition-colors hover:bg-slate-50 -mx-2 px-2 rounded-md"
              to={(drafts ? "/draft/" : "/track/") + x.id}
            >
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-gov-sky text-gov-blue">
                <Icon size={18} />
              </span>
              <span className="min-w-0 flex-1">
                <strong className="block truncate font-semibold text-gov-navy group-hover:text-gov-blue">
                  {x.title}
                </strong>
                <small className="text-xs text-gov-muted">{date(x.date)}</small>
              </span>
              <span className="gov-pill max-w-[45%] shrink-0">{label(x.state)}</span>
              <ArrowRight
                size={16}
                className="shrink-0 text-slate-400 group-hover:text-gov-blue"
              />
            </Link>
          </li>
        ))}
      </ul>
      {(page > 0 || q.data?.length === size) && (
        <Pager page={page} set={set} more={q.data?.length === size} />
      )}
    </Panel>
  );
}

export function Dashboard() {
  const { t } = useLang(),
    me = useSyncExternalStore(session.subscribe, session.get);
  return (
    <section className="gov-container space-y-8 py-8 pb-16">
      <div className="flex flex-col gap-5 rounded-2xl border border-gov-border bg-linear-to-r from-[#faf9ed] to-gov-sky p-6 sm:flex-row sm:items-center sm:justify-between sm:p-9">
        <div>
          <p className="gov-eyebrow wrap-anywhere">{me?.display_name}</p>
          <h1 className="gov-section-title mt-2 sm:text-4xl">{t("dashboard")}</h1>
          <p className="mt-2 text-sm text-gov-muted">{t("guide")}</p>
        </div>
        <Button asChild className="shrink-0">
          <Link to="/intake">
            <FilePenLine size={17} />
            {t("submit")}
          </Link>
        </Button>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Listing drafts={false} />
        <Listing drafts />
      </div>
      {import.meta.env.VITE_NATIVE_FIXTURE_PILOT === "true" && <PilotSpeech />}
    </section>
  );
}

export function Lookup() {
  const { t } = useLang(),
    nav = useNavigate(),
    [ref, set] = useState(""),
    a = useAction();
  return (
    <Frame title={t("track")}>
      <Panel title={t("reference")}>
        <form
          onSubmit={(e) =>
            submit(e, () =>
              a.act(async () => {
                const row = await api(
                  "/grievances/by-reference/" + encodeURIComponent(ref.trim()),
                  grievance,
                );
                nav("/track/" + row.id);
              }),
            )
          }
        >
          <Field label={t("reference")}>
            <input
              required
              maxLength={100}
              value={ref}
              onChange={(e) => set(e.target.value)}
              placeholder="SAM-…"
            />
          </Field>
          <Button disabled={a.pending}>
            <Search size={16} />
            {t("lookup")}
          </Button>
          <Notice error={a.error} />
        </form>
      </Panel>
    </Frame>
  );
}

export function Tracking() {
  const { id } = useParams(),
    { t, label, date } = useLang(),
    [page, set] = useState(0),
    url = "/grievances/" + encodeURIComponent(id ?? "");
  const q = useQuery({
      queryKey: ["grievance", id],
      queryFn: ({ signal }) => api(url, grievance, { signal }),
    }),
    h = useQuery({
      queryKey: ["history", id, page],
      enabled: q.isSuccess,
      queryFn: ({ signal }) =>
        api(url + "/history?limit=10&offset=" + page * size, event.array(), {
          signal,
        }),
    });
  return (
    <Frame title={t("track")}>
      <Notice error={q.error} />
      {q.isPending && <p className="text-gov-muted">{t("loading")}</p>}
      {q.data && (
        <>
          <Panel title={q.data.reference}>
            <span className="gov-pill">{label(q.data.status)}</span>
            <p className="text-sm text-gov-muted">{date(q.data.created_at)}</p>
            <p className="mt-3 rounded-md border border-gov-border bg-slate-50 p-4 text-sm leading-relaxed whitespace-pre-wrap">
              {q.data.complaint_text}
            </p>
          </Panel>
          <Panel title={t("timeline")}>
            <Notice error={h.error} />
            {h.isPending && t("loading")}
            {h.data?.length === 0 && t("empty")}
            <ol className="relative ml-3 space-y-4 border-l-2 border-gov-blue/30 pl-6">
              {h.data?.map((x, i) => (
                <li key={i} className="relative">
                  <span className="absolute -left-[1.6rem] top-1 h-3 w-3 rounded-full border-2 border-white bg-gov-blue shadow-sm" />
                  <strong className="block text-gov-navy">{label(x.new_status)}</strong>
                  <time className="text-xs text-gov-muted">{date(x.created_at)}</time>
                </li>
              ))}
            </ol>
            <Pager page={page} set={set} more={h.data?.length === size} />
          </Panel>
          <Panel title={t("feedback")}>
            {import.meta.env.VITE_CASEWORK_ENABLED === "true" && id ? (
              <Resolutions id={id} />
            ) : (
              <p className="text-sm text-gov-muted">{t("unavailable")}</p>
            )}
          </Panel>
        </>
      )}
    </Frame>
  );
}