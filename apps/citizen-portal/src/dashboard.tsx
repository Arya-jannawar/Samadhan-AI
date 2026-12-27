import { Resolutions } from "./resolutions";
import { useState, useSyncExternalStore } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { FilePenLine, Search, ArrowRight } from "lucide-react";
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
    <div className="pager">
      <Button variant="quiet" disabled={!page} onClick={() => set(page - 1)}>
        {t("prev")}
      </Button>
      <span>{page + 1}</span>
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
  return (
    <Panel title={t(drafts ? "drafts" : "cases")}>
      {q.isPending && <p role="status">{t("loading")}</p>}
      <Notice error={q.error} />
      {q.isError && <Button onClick={() => q.refetch()}>{t("retry")}</Button>}
      {q.data?.length === 0 && <p>{t("empty")}</p>}
      <ul className="records">
        {q.data?.map((x) => (
          <li key={x.id}>
            <Link to={(drafts ? "/draft/" : "/track/") + x.id}>
              <span>
                <strong>{x.title}</strong>
                <small>{date(x.date)}</small>
              </span>
              <span className="pill">{label(x.state)}</span>
              <ArrowRight size={16} />
            </Link>
          </li>
        ))}
      </ul>
      <Pager page={page} set={set} more={q.data?.length === size} />
    </Panel>
  );
}
export function Dashboard() {
  const { t } = useLang(),
    me = useSyncExternalStore(session.subscribe, session.get);
  return (
    <section className="wrap inner">
      <div className="page-head">
        <div>
          <p className="eyebrow">{me?.display_name}</p>
          <h1>{t("dashboard")}</h1>
        </div>
        <Button asChild>
          <Link to="/intake">
            <FilePenLine size={17} />
            {t("submit")}
          </Link>
        </Button>
      </div>
      <Listing drafts={false} />
      <Listing drafts />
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
      {q.isPending && <p>{t("loading")}</p>}
      {q.data && (
        <>
          <Panel title={q.data.reference}>
            <span className="pill">{label(q.data.status)}</span>
            <p>{date(q.data.created_at)}</p>
            <p className="verbatim">{q.data.complaint_text}</p>
          </Panel>
          <Panel title={t("timeline")}>
            <Notice error={h.error} />
            {h.isPending && t("loading")}
            {h.data?.length === 0 && t("empty")}
            <ol className="timeline">
              {h.data?.map((x, i) => (
                <li key={i}>
                  <strong>{label(x.new_status)}</strong>
                  <time>{date(x.created_at)}</time>
                </li>
              ))}
            </ol>
            <Pager page={page} set={set} more={h.data?.length === size} />
          </Panel>
          <Panel title={t("feedback")}>
            <>
              {import.meta.env.VITE_CASEWORK_ENABLED === "true" && id ? (
                <Resolutions id={id} />
              ) : (
                <p>{t("unavailable")}</p>
              )}
            </>
          </Panel>
        </>
      )}
    </Frame>
  );
}
