import { useNavigate } from "react-router-dom";
import { draft } from "./contracts";
import { Panel } from "./common";
import { Notifications } from "./notifications";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { api, ApiError, cache } from "./api";
import { useLang } from "./i18n";
import { Notice, Field, useAction } from "./common";
import { Button } from "./components/ui/button";
const revision = z.object({
  actor_type: z.enum(["HUMAN", "SYSTEM"]).optional(),
  id: z.uuid(),
  action: z.enum(["resolve", "accept", "dispute"]),
  version: z.number().int(),
  note: z.string().nullable(),
  at: z.string(),
});
const response = z.object({
  status: z.string(),
  version: z.number().int().positive(),
  receipt_available: z.boolean().optional(),
  history: revision.array(),
});
export function Resolutions({ id }: { id: string }) {
  const nav = useNavigate(), receipt = useAction();
  const url = "/casework/mine/" + id,
    [page, setPage] = useState(0),
    { t, locale, date } = useLang(),
    query = useQuery({
      queryKey: [url, page],
      queryFn: ({ signal }) =>
        api(url + "/resolutions?limit=10&offset=" + 10 * page, response, {
          signal,
        }),
    }),
    [note, setNote] = useState(""),
    [choice, setChoice] = useState(""),
    [agree, setAgreed] = useState(false),
    [ambiguous, setUncertain] = useState(false),
    a = useAction(),
    tr = (en: string, hi: string, mr: string) =>
      locale === "hi" ? hi : locale === "mr" ? mr : en;
  const current = query.data?.history[0];
  const [seen, setReviewedVersion] = useState<number | null>(null);
  return (
    <>
      {import.meta.env.VITE_PHASE10_LAB === "true" && <Notifications id={id} />}
      <Notice error={query.error ?? a.error} />
      {query.isPending && t("loading")}
      {!query.isError && query.data && (
        <>
          {import.meta.env.VITE_PHASE11_LAB === "true" && query.data.receipt_available === true && !query.isFetching && (
            <Panel title="Replacement tracking receipt">
              <p>Request a digital copy of the tracking reference. Your original grievance keeps its status.</p>
              <Button disabled={receipt.pending} onClick={() => receipt.act(async () => {
                const d = await api("/casework/mine/" + id + "/receipt-draft", draft, { method: "POST" });
                nav("/draft/" + d.id);
              })}>Prepare receipt request</Button>
              <Notice error={receipt.error} />
            </Panel>
          )}
          {query.data.history.length === 0 && <p>{t("empty")}</p>}
          {query.data.history.map((h) => (
            <article key={h.id}>
              <strong>
                {h.action === "resolve" && h.actor_type === "SYSTEM" ? tr("Automated resolution", "स्वचालित समाधान", "स्वयंचलित निराकरण") : h.action === "resolve"
                  ? tr(
                      "Officer resolution",
                      "अधिकारी समाधान",
                      "अधिकाऱ्याचा निर्णय",
                    )
                  : h.action === "accept"
                    ? tr("Accepted", "स्वीकृत", "स्वीकारले")
                    : tr("Disputed", "आपत्ति", "हरकत")}
              </strong>
              <p>{h.note}</p>
              <time>{date(h.at)}</time>
            </article>
          ))}
          <div className="pager">
            <Button
              disabled={!page}
              onClick={() => {
                setPage(page - 1);
                setAgreed(false);
              }}
            >
              {t("prev")}
            </Button>
            <Button
              disabled={query.data.history.length < 10}
              onClick={() => {
                setPage(page + 1);
                setAgreed(false);
              }}
            >
              {t("next")}
            </Button>
          </div>
          {page === 0 &&
            query.data.status === "resolved" &&
            current?.action === "resolve" && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (
                    !agree ||
                    seen !== query.data.version ||
                    !choice ||
                    ambiguous
                  )
                    return;
                  void a.act(async () => {
                    try {
                      await api(
                        url + "/decisions",
                        z.object({
                          version: z.number(),
                          status: z.enum(["closed", "reopened"]),
                        }),
                        {
                          method: "POST",
                          body: {
                            action: choice,
                            confirmed: true,
                            version: seen,
                            resolution: current.id,
                            ...(note.trim() ? { note: note.trim() } : {}),
                          },
                        },
                      );
                      setNote("");
                      setChoice("");
                    } catch (e) {
                      if (
                        e instanceof ApiError &&
                        (e.status === 0 || e.status >= 500)
                      )
                        setUncertain(true);
                      throw e;
                    } finally {
                      setAgreed(false);
                      await cache.invalidateQueries();
                    }
                  });
                }}
              >
                <Field
                  label={tr("Your decision", "आपका निर्णय", "तुमचा निर्णय")}
                >
                  <select
                    value={choice}
                    onChange={(e) => {
                      setChoice(e.target.value);
                      setAgreed(false);
                    }}
                    required
                  >
                    <option value="">—</option>
                    <option value="accept">
                      {tr(
                        "Accept and close",
                        "स्वीकार करें और बंद करें",
                        "स्वीकारून बंद करा",
                      )}
                    </option>
                    <option value="dispute">
                      {tr(
                        "Dispute and reopen",
                        "आपत्ति और पुनः खोलें",
                        "हरकत घेऊन पुन्हा उघडा",
                      )}
                    </option>
                  </select>
                </Field>
                <Field
                  label={tr(
                    "Feedback or dispute reason",
                    "प्रतिक्रिया या आपत्ति का कारण",
                    "अभिप्राय किंवा हरकतीचे कारण",
                  )}
                >
                  <textarea
                    value={note}
                    maxLength={2000}
                    required={choice === "dispute"}
                    onChange={(e) => {
                      setNote(e.target.value);
                      setAgreed(false);
                    }}
                  />
                </Field>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={agree && seen === query.data.version}
                    onChange={(e) => {
                      setReviewedVersion(query.data.version);
                      setAgreed(e.target.checked);
                    }}
                  />
                  {tr(
                    "I confirm this decision",
                    "मैं इस निर्णय की पुष्टि करता/करती हूँ",
                    "मी या निर्णयाची पुष्टी करतो/करते",
                  )}
                </label>
                <Button
                  disabled={
                    !choice ||
                    !agree ||
                    seen !== query.data.version ||
                    a.pending ||
                    ambiguous
                  }
                >
                  {tr("Submit decision", "निर्णय भेजें", "निर्णय नोंदवा")}
                </Button>
              </form>
            )}
        </>
      )}
    </>
  );
}
