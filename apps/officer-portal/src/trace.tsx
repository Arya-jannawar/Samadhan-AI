import { Button } from "./components/ui/button";
import { useState } from "react";
import { z } from "zod";
import { Panel, useRead, useText } from "./ui";

const nodes = ["privacy", "intake", "classification", "rag", "duplicate", "sla", "human", "finish"] as const;
const timeline = z.array(z.strictObject({
  run: z.uuid(), correlation: z.uuid(),
  started: z.iso.datetime({offset: true}), finished: z.iso.datetime({offset: true}),
  node: z.enum(nodes), handoff: z.enum([...nodes, "end"]),
  tool: z.enum(["work_order", "start", "resolve", "route", "assign", "simulated_notification",
    "current_scope", "structured_extraction", "local_extraction", "category_check",
    "recommendation_receipt", "duplicate_detection", "sla_assessment", "clarification",
    "registration", "duplicate_decision", "escalation_decision"]).nullable(),
  execution: z.enum(["local", "provider_configured", "human"]),
  reason: z.enum(["clarification", "confirmation", "sensitive_review", "classification_review",
    "duplicate_review", "escalation_review"]).nullable(),
  outcome: z.enum(["running", "waiting", "registered", "advisory", "cancelled", "unavailable",
    "denied", "conflict", "reconcile", "budget_exhausted"]),
  retry: z.number().int().min(0).max(1),
  error: z.enum(["invalid_structured_output", "provider_timeout", "dependency_unavailable",
    "permission_denied", "stale_version", "transaction_uncertain", "budget_exhausted"]).nullable(),
})).max(100);

export function CaseTrace({path}: {path: string}) {
  const t = useText();
  const [filter, setFilter] = useState("");
  const [active, setActive] = useState("");
  const [showAudit, setShowAudit] = useState(false);
  const audit = useRead(path + "/automation-audit", z.array(z.object({
    receipt:z.uuid(),actor:z.literal("AI_SYSTEM"),timestamp:z.string(),tool:z.string(),reason:z.string(),
    execution:z.enum(["local_inference","deterministic_fulfillment"]),model:z.string().nullable(),
    confidence:z.number().min(0).max(1).nullable()
  })).max(20),showAudit);
  const valid = !filter || z.uuid().safeParse(filter).success;
  const events = useRead(path + "/trace" + (active ? "?correlation=" + active : ""), timeline);
  return <Panel title={t("Local case timeline", "स्थानीय घटना क्रम", "स्थानिक घटनाक्रम")}>
    <form onSubmit={e => {
      e.preventDefault();
      if (valid) setActive(filter);
    }}>
      <label>{t("Correlation ID", "सहसंबंध आईडी", "सहसंबंध आयडी")}
        <input value={filter} aria-invalid={!valid} onChange={e => setFilter(e.target.value.trim())}/>
      </label>
      {!valid && <span role="status">{t("Enter a valid UUID.", "मान्य UUID दर्ज करें।", "वैध UUID द्या.")}</span>}
      <Button disabled={!valid}>{t("Filter", "छाँटें", "गाळणी लावा")}</Button>
      <Button type="button" disabled={events.isFetching} onClick={() => void events.refetch()}>
        {t("Refresh timeline", "घटना क्रम फिर देखें", "घटनाक्रम पुन्हा पाहा")}
      </Button>
    </form>
    {events.isError && <p role="alert">{t("Timeline unavailable for this case.", "इस मामले का घटना क्रम उपलब्ध नहीं है।", "या प्रकरणाचा घटनाक्रम उपलब्ध नाही.")}</p>}
    <p role="status">{events.isLoading ? t("Loading events", "लोड हो रहा है", "लोड होत आहे") :
      events.data?.length === 0 ? t("No recorded events", "कोई घटना दर्ज नहीं", "घटना नोंदलेली नाही") : ""}</p>
    <ol className="case-trace">{events.data?.map((e,i) => <li key={e.run+i}>
      <time dateTime={e.started}>{e.started}</time>
      <p><strong>{e.node} → {e.handoff}</strong> · {e.outcome} · {
        e.execution === "human" ? t("Human decision", "मानवीय निर्णय", "मानवी निर्णय") :
        e.execution === "local" ? t("Local processing", "स्थानीय प्रसंस्करण", "स्थानिक प्रक्रिया") :
        t("Provider configured", "प्रदाता कॉन्फ़िगर किया गया", "प्रदाता संरचित आहे")
      }</p>
      <p>{Math.max(0, Date.parse(e.finished)-Date.parse(e.started))} ms · {t("Retries", "पुनः प्रयास", "पुन्हा प्रयत्न")} {e.retry}
        {e.tool && " · "+e.tool}{e.reason && " · "+e.reason}{e.error && " · "+e.error}</p>
      <p>{t("Run ID", "रन आईडी", "रन आयडी")} <code>{e.run}</code></p>
      <p>{t("Correlation ID", "सहसंबंध आईडी", "सहसंबंध आयडी")} <code>{e.correlation}</code></p>
    </li>)}</ol>
    <button type="button" onClick={() => setShowAudit(!showAudit)} aria-expanded={showAudit}>
      {t("Case automation audit","मामले का स्वचालन ऑडिट","प्रकरणाचे स्वयंचलन लेखापरीक्षण")}
    </button>
    {showAudit && <section aria-live="polite">
      {audit.isLoading && <p>{t("Loading records","रिकॉर्ड लोड हो रहे हैं","नोंदी लोड होत आहेत")}</p>}
      {audit.isError && <p role="alert">{t("Audit unavailable","ऑडिट उपलब्ध नहीं है","लेखापरीक्षण उपलब्ध नाही")}</p>}
      {audit.data?.length===0 && <p>{t("No automation records","कोई स्वचालन रिकॉर्ड नहीं","स्वयंचलनाच्या नोंदी नाहीत")}</p>}
      {audit.data?.map(e=><article key={e.receipt}><strong>{e.actor} · {e.tool}</strong>
        <p>{e.timestamp} · {e.reason} · {e.execution}</p>
        {e.model && <p>{e.model}{e.confidence !== null && " · "+ t("Uncalibrated score","अंशांकित न किया गया स्कोर","अप्रमाणित गुण") +" "+e.confidence}</p>}
      </article>)}
    </section>}
  </Panel>;
}
