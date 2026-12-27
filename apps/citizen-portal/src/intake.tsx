import { Voice } from "./voice";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { MessageCircle, FileCheck2, Send, ShieldCheck } from "lucide-react";
import { api, ApiError } from "./api";
import {
  analysis,
  draft,
  grievance,
  preview,
  question,
  workflow,
  type Draft,
  type Flow,
  type Locale,
  type Preview,
} from "./contracts";
import { useLang } from "./i18n";
import { Field, Frame, Notice, Panel, submit, useAction } from "./common";
import { Button } from "./components/ui/button";

function Editor({
  initial,
  onSave,
  busy,
}: {
  initial?: Draft;
  onSave: (x: {
    complaint_text: string;
    locality: string | null;
    taluka: string | null;
    language: Locale;
  }) => void;
  busy: boolean;
}) {
  const { t, locale } = useLang(),
    [text, setText] = useState(initial?.complaint_text ?? ""),
    [loc, setLoc] = useState(initial?.locality ?? ""),
    [area, setArea] = useState(initial?.taluka ?? ""),
    [lang, setLang] = useState<Locale>(initial?.language ?? locale);
  return (
    <form
      onSubmit={(e) =>
        submit(e, () => {
          if (text.trim())
            onSave({
              complaint_text: text.trim(),
              language: lang,
              locality: loc.trim() || null,
              taluka: area.trim() || null,
            });
        })
      }
    >
      {import.meta.env.VITE_PHASE10_LAB === "true" && (
        <Voice
          key={initial?.version ?? 0}
          language={lang}
          draft={initial}
          onUse={setText}
        />
      )}
      <Field label={t("description")}>
        <textarea
          required
          rows={5}
          maxLength={10000}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </Field>
      <div className="columns">
        <Field label={t("locality") + " · " + t("optional")}>
          <input
            maxLength={255}
            value={loc}
            onChange={(e) => setLoc(e.target.value)}
          />
        </Field>
        <Field label={t("taluka") + " · " + t("optional")}>
          <input
            maxLength={255}
            value={area}
            onChange={(e) => setArea(e.target.value)}
          />
        </Field>
      </div>
      <Field label={t("language")}>
        <select
          value={lang}
          onChange={(e) => setLang(e.target.value as Locale)}
        >
          <option value="en">English</option>
          <option value="hi">हिन्दी</option>
          <option value="mr">मराठी</option>
        </select>
      </Field>
      <Button disabled={busy || !text.trim()}>
        <Send size={17} />
        {t("save")}
      </Button>
    </form>
  );
}
export function NewDraft() {
  const { t } = useLang(),
    a = useAction(),
    nav = useNavigate();
  const [uncertain, setUncertain] = useState(false);
  return (
    <Frame title={t("submit")}>
      <Panel title={t("describe")}>
        <p>{t("localNote")}</p>
        <Editor
          busy={a.pending || uncertain}
          onSave={(x) =>
            a.act(async () => {
              try {
                const d = await api("/grievance-drafts", draft, {
                  method: "POST",
                  body: x,
                });
                nav("/draft/" + d.id, { replace: true });
              } catch (e) {
                if (
                  e instanceof ApiError &&
                  (e.status === 0 || e.status >= 500)
                )
                  setUncertain(true);
                throw e;
              }
            })
          }
        />
        <Notice error={a.error} />
        {uncertain && <Link to="/dashboard">{t("manual")}</Link>}
      </Panel>
    </Frame>
  );
}
export function DraftPage() {
  const { id } = useParams(),
    { t } = useLang();
  const q = useQuery({
    queryKey: ["draft", id],
    queryFn: ({ signal }) =>
      api("/grievance-drafts/" + encodeURIComponent(id ?? ""), draft, {
        signal,
      }),
    refetchOnReconnect: false,
  });
  return (
    <Frame title={t("submit")}>
      <Notice error={q.error} />
      {q.isPending && t("loading")}
      {q.data && <Conversation key={q.data.id} initial={q.data} />}
    </Frame>
  );
}
function Conversation({ initial }: { initial: Draft }) {
  const { t, label } = useLang(),
    nav = useNavigate(),
    a = useAction(),
    [d, setD] = useState(initial),
    [editing, edit] = useState(false),
    [p, setP] = useState<Preview | null>(null),
    [agree, setAgree] = useState(false),
    [answer, setAnswer] = useState(""),
    [f, setF] = useState<Flow | null>(null),
    [history, setHistory] = useState<{ q: string; a: string }[]>([]),
    [lost, setLost] = useState(false),
    [ambiguous, setAmbiguous] = useState(false);
  const url = "/grievance-drafts/" + d.id,
    locked = ["abandoned", "confirmed"].includes(d.state);
  const qs = useQuery({
    queryKey: ["questions", d.id, d.version],
    enabled: !locked,
    queryFn: ({ signal }) =>
      api(url + "/clarifications", question.array(), { signal }),
  });
  const active = f && f.outcome === "waiting",
    current = active ? qs.data?.find((x) => x.id === f.target) : qs.data?.[0];
  function clear() {
    setP(null);
    setAgree(false);
  }
  async function reload() {
    const fresh = await api(url, draft);
    setD(fresh);
    clear();
    setAnswer("");
  }
  function takeFlow(next: Flow) {
    setF(next);
    if (next.outcome === "registered" && next.registered_grievance)
      nav("/track/" + next.registered_grievance, { replace: true });
  }
  async function resume(
    decision: string,
    payload: Record<string, unknown> = {},
  ) {
    if (!f?.interrupt_id) throw new ApiError(409);
    try {
      const next = await api("/workflows/" + f.run + "/resume", workflow, {
        method: "POST",
        body: {
          decision,
          revision: f.revision,
          interrupt_id: f.interrupt_id,
          ...payload,
        },
      });
      takeFlow(next);
      return next;
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setLost(true);
      throw e;
    }
  }
  function work(fn: () => Promise<void>) {
    void a.act(async () => {
      try {
        await fn();
      } catch (e) {
        clear();
        if (e instanceof ApiError && e.status === 409) {
          await reload();
        }
        throw e;
      }
    });
  }
  useEffect(() => {
    setAnswer("");
  }, [current?.id]);
  async function getPreview() {
    const data = await api(url + "/preview", preview);
    setD(data.draft);
    setP(data);
    setAgree(false);
  }
  function respond(unknown: boolean) {
    if (!current) return;
    const q = current;
    work(async () => {
      const payload = {
        expected_version: d.version,
        unknown,
        ...(!unknown ? { answer: answer.trim() } : {}),
      };
      if (active) {
        await resume("clarify", { clarification: payload });
        await reload();
      } else {
        setD(
          await api(url + "/clarifications/" + q.id + "/answer", draft, {
            method: "POST",
            body: payload,
          }),
        );
      }
      setHistory((h) => [
        ...h,
        { q: q.question, a: unknown ? t("unknown") : answer.trim() },
      ]);
      setAnswer("");
      clear();
    });
  }
  async function confirm() {
    if (!p || !agree) return;
    const payload = {
      expected_version: p.draft.version,
      confirmed: true,
      preview_token: p.preview_token,
    };
    try {
      if (active) {
        await resume("confirm", { confirmation: payload });
        clear();
      } else {
        const g = await api(url + "/confirm", grievance, {
          method: "POST",
          body: payload,
        });
        nav("/track/" + g.id, { replace: true });
      }
    } catch (e) {
      if (e instanceof ApiError && (e.status === 0 || e.status >= 500))
        setAmbiguous(true);
      throw e;
    }
  }
  return (
    <>
      <div className="notice info">
        <ShieldCheck size={19} />
        {t("localNote")}
      </div>
      <Panel title={t("description")}>
        <div className="bubble citizen">{d.complaint_text}</div>
        <p>
          <span className="pill">{label(d.state)}</span>
        </p>
        {!locked && !f && (
          <Button
            variant="secondary"
            onClick={() => {
              edit(!editing);
              clear();
            }}
          >
            {t(editing ? "cancel" : "edit")}
          </Button>
        )}
        {editing && (
          <Editor
            initial={d}
            busy={a.pending}
            onSave={(x) =>
              work(async () => {
                setD(
                  await api(url, draft, {
                    method: "PATCH",
                    body: { ...x, expected_version: d.version },
                  }),
                );
                edit(false);
                setHistory([]);
                clear();
              })
            }
          />
        )}
      </Panel>
      <Notice error={a.error} />
      {locked || ambiguous || lost ? (
        <Panel title={t("status")}>
          <p>{lost ? t("lost") : ambiguous ? t("error") : label(d.state)}</p>
          <Link to="/dashboard">{t("manual")}</Link>
        </Panel>
      ) : (
        !editing && (
          <>
            {import.meta.env.VITE_WORKFLOW_ENABLED === "true" && (
              <Panel title={t("workflow")}>
                <p>{t("workflowNote")}</p>
                {!f ? (
                  <Button
                    variant="secondary"
                    disabled={a.pending}
                    onClick={() =>
                      work(async () => {
                        clear();
                        takeFlow(
                          await api("/workflows", workflow, {
                            method: "POST",
                            body: { kind: "draft", resource: d.id },
                          }),
                        );
                      })
                    }
                  >
                    {t("start")}
                  </Button>
                ) : (
                  <>
                    <p aria-live="polite">{label(f.gate ?? f.outcome)}</p>
                    <div className="actions">
                      <Button
                        variant="secondary"
                        disabled={a.pending}
                        onClick={() =>
                          work(async () => {
                            try {
                              takeFlow(
                                await api("/workflows/" + f.run, workflow),
                              );
                            } catch (e) {
                              if (e instanceof ApiError && e.status === 404)
                                setLost(true);
                              throw e;
                            }
                          })
                        }
                      >
                        {t("refresh")}
                      </Button>
                      {active && (
                        <>
                          <Button
                            variant="secondary"
                            disabled={a.pending}
                            onClick={() =>
                              work(async () => {
                                await resume("recheck");
                                await reload();
                              })
                            }
                          >
                            {t("recheck")}
                          </Button>
                          <Button
                            variant="quiet"
                            disabled={a.pending}
                            onClick={() =>
                              work(async () => {
                                await resume("cancel");
                                clear();
                              })
                            }
                          >
                            {t("cancel")}
                          </Button>
                        </>
                      )}
                      {!active && <Link to="/dashboard">{t("manual")}</Link>}
                    </div>
                  </>
                )}
              </Panel>
            )}
            {!f && (
              <Panel title={t("local")}>
                <Button
                  variant="secondary"
                  disabled={a.pending}
                  onClick={() =>
                    work(async () => {
                      const r = await api(url + "/analyze", analysis, {
                        method: "POST",
                        body: { expected_version: d.version },
                      });
                      setD(r.draft);
                      await getPreview();
                    })
                  }
                >
                  {t("analyze")}
                </Button>
              </Panel>
            )}
            {(!f || (active && f.gate === "clarification")) && (
              <Panel title={t("questions")}>
                <Notice error={qs.error} />
                {history.map((v, i) => (
                  <div key={i}>
                    <p className="bubble">{v.q}</p>
                    <p className="bubble citizen">{v.a}</p>
                  </div>
                ))}
                {current ? (
                  <>
                    <p className="bubble">
                      <MessageCircle size={18} />
                      {current.question}
                    </p>
                    <form onSubmit={(e) => submit(e, () => respond(false))}>
                      <Field label={t("answer")}>
                        <input
                          value={answer}
                          onChange={(e) => setAnswer(e.target.value)}
                          maxLength={255}
                        />
                      </Field>
                      <div className="actions">
                        <Button disabled={a.pending || !answer.trim()}>
                          {t("send")}
                        </Button>
                        <Button
                          type="button"
                          variant="secondary"
                          disabled={a.pending}
                          onClick={() => respond(true)}
                        >
                          {t("unknown")}
                        </Button>
                      </div>
                    </form>
                  </>
                ) : (
                  <p>{qs.isPending ? t("loading") : t("review")}</p>
                )}
              </Panel>
            )}
            {(!f || (active && f.gate === "confirmation")) && (
              <Panel title={t("review")}>
                <Button
                  variant="secondary"
                  disabled={a.pending}
                  onClick={() => work(getPreview)}
                >
                  <FileCheck2 size={17} />
                  {t("preview")}
                </Button>
                {p && (
                  <>
                    <dl>
                      {(
                        [
                          [
                            t("description"),
                            p.draft.summary ?? p.draft.complaint_text,
                          ],
                          [t("locality"), p.draft.locality],
                          [t("taluka"), p.draft.taluka],
                          [
                            t("category"),
                            p.classification.candidate_category_id ??
                              t("noProposal"),
                          ],
                          [
                            t("dept"),
                            p.classification.recommended_department_id ??
                              t("noProposal"),
                          ],
                          ...p.clarification_answers.map((x) => [
                            t(
                              x.question_type === "locality"
                                ? "locality"
                                : x.question_type === "taluka"
                                  ? "taluka"
                                  : "onset",
                            ),
                            x.is_unknown ? t("unknown") : x.answer,
                          ]),
                        ] as (string | null)[][]
                      ).map(
                        ([k, v], i) =>
                          v && (
                            <div key={i}>
                              <dt>{k}</dt>
                              <dd>{v}</dd>
                            </div>
                          ),
                      )}
                    </dl>
                    {p.draft.human_review_required && (
                      <p className="pill">{t("reviewNeeded")}</p>
                    )}
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={agree}
                        onChange={(e) => setAgree(e.target.checked)}
                      />
                      {t("agree")}
                    </label>
                    <Button
                      disabled={!agree || a.pending}
                      onClick={() => work(confirm)}
                    >
                      {t("confirm")}
                    </Button>
                  </>
                )}
              </Panel>
            )}
          </>
        )
      )}
    </>
  );
}
