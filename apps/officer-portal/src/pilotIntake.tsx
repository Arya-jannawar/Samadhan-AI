import { pilotStatements, type PilotLanguage } from "../../../packages/ui/pilotFixtures";
import { useState } from "react";
import { z } from "zod";
import { api } from "./api";

const result=z.object({
  withheld_fields:z.array(z.enum(["location","onset"])), task:z.literal("intake"), citizen_question:z.string().nullable(), decision:z.string(), department:z.string().nullable(),
  classification_evidence:z.object({qwen:z.string().nullable(),lexical:z.string().nullable(),semantic:z.object({category:z.string().nullable(),cosine:z.number(),margin:z.number()})}),
  proposal:z.object({category:z.string().nullable(), description:z.string().nullable(), location:z.string().nullable(),
    onset:z.string().nullable(), clarify:z.string().nullable()}),
  measurement:z.object({cold_process_ms:z.number().nonnegative()}),
});

export function PilotIntake() {
  const [data,setData]=useState<z.infer<typeof result> | null>(null), [busy,setBusy]=useState(false), [status,setStatus]=useState("");
  const [language,setLanguage]=useState<PilotLanguage>("en");
  async function analyze() {
    setBusy(true); setData(null); setStatus("Running the local model…");
    try {
      const r=await api("/local-model-pilot/intake",result,{method:"POST",
        body:{fixture:"approved-pipe-sentence",consent:"explicit",language}});
      setData(r); setStatus(`Qwen completed in ${(r.measurement.cold_process_ms/1000).toFixed(1)} seconds including model loading.`);
    } catch {setStatus("No validated result is available. The case queue remains available.");}
    finally {setBusy(false);}
  }
  return <section className="panel"><h2>Local intake demonstration</h2>
    <p>Analyze the fictional sentence “{pilotStatements[language]}”. This advisory has no effect on case records.</p>
    <label>Fixture language <select value={language} disabled={busy} onChange={e=>{setLanguage(e.target.value as PilotLanguage);setData(null);setStatus("");}}>
      <option value="en">English</option><option value="hi">हिन्दी</option><option value="mr">मराठी</option><option value="mixed">Hindi + English</option>
    </select></label>
    <button type="button" onClick={analyze} disabled={busy}>Analyze the fictional sentence</button>
    <p role="status">{status}</p>
    {data && <dl><dt>Extracted description</dt><dd>{data.proposal.description ?? "Unspecified"}</dd>
      <dt>Proposed category</dt><dd>{data.proposal.category ?? "Abstained"}</dd>
      <dt>Catalog checks</dt><dd>Qwen: {data.classification_evidence.qwen ?? "withheld"} · lexical: {data.classification_evidence.lexical ?? "abstained"} · E5: {data.classification_evidence.semantic.category ?? "abstained"}. E5 cosine {data.classification_evidence.semantic.cosine.toFixed(3)}, lead over runner-up {data.classification_evidence.semantic.margin.toFixed(3)}. These scores are uncalibrated.</dd>
      <dt>Responsible department</dt><dd>{data.department ?? "Awaiting review"}</dd>
      {data.withheld_fields.length > 0 && <><dt>Needs citizen confirmation</dt><dd>{data.withheld_fields.join(", ")}</dd></>}
      <dt>Model clarification suggestion</dt><dd>{data.proposal.clarify ?? "None proposed"}</dd>
      <dt>Question for the citizen</dt><dd>{data.citizen_question ?? "No clarification needed"}</dd>
    </dl>}
  </section>;
}
