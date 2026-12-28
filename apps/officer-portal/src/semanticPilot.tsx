import { useState } from "react";
import { z } from "zod";
import { api } from "./api";

const response = z.object({
  task: z.literal("semantic"),
  retrieval: z.object({ queries: z.array(z.object({
    query: z.string(),
    hits: z.array(z.object({ source: z.string(), cosine: z.number(), source_sha256: z.string() })),
  })) }),
  duplicates: z.array(z.object({ languages: z.array(z.string()), cosine: z.number(), same_context_score: z.number().nullable() })),
});

export function SemanticPilot() {
  const [data,setData]=useState<z.infer<typeof response>|null>(null);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  async function inspect() {
    setBusy(true);setData(null);setMessage("Encoding the approved fictional records locally…");
    try {
      const r=await api("/local-model-pilot/semantic",response,{method:"POST",body:{fixture:"reviewed-semantic-roster",consent:"explicit"}});
      setData(r);setMessage("Scoped retrieval complete. Source matches require human review before any evidence release.");
    } catch {setMessage("The local semantic worker is unavailable.");}
    finally {setBusy(false);}
  }
  return <section className="panel"><h2>Historical retrieval and incident similarity</h2>
    <p>Compare the reviewed fictional corpus using multilingual E5 embeddings.</p>
    <button type="button" disabled={busy} onClick={inspect}>Inspect fictional semantic results</button>
    <p role="status">{message}</p>
    {data && <><h3>Retrieved source references</h3><ul>{data.retrieval.queries.map(q=><li key={q.query}>
      <details><summary>{q.query} · {q.hits.length ? q.hits.length + " scoped matches" : "abstained"}</summary><ul>{q.hits.map(h=><li key={h.source}>
        {h.source} · cosine {h.cosine.toFixed(3)} · <code style={{overflowWrap:"anywhere"}}>{h.source_sha256}</code>
      </li>)}</ul></details></li>)}</ul><h3>Fictional incident comparisons</h3>
      <p>Scores use a shared category, location and one-day interval. Different-area and expired-window checks withhold candidates.</p>
      <ul>{data.duplicates.map(pair=><li key={pair.languages.join("-")}>{pair.languages.join(" / ")} · cosine {pair.cosine.toFixed(3)} · candidate score {pair.same_context_score?.toFixed(3) ?? "withheld"}</li>)}</ul>
    </>}
  </section>;
}
