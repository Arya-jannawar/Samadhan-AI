import { z } from "zod";
import { Notice, Panel, useRead } from "./ui";

const latencySchema = z.object({
  sample_size: z.number(),
  mean_ms: z.number(),
  median_ms: z.number(),
  p95_ms: z.number(),
});

const evaluationSchema = z.object({
  evaluated_at: z.string().nullable(),
  datasets: z.object({
    status: z.string(),
    source: z.string().optional(),
    import_outcome: z.string().optional(),
    database_counts: z.record(z.string(), z.number()).optional(),
  }),
  rag: z.object({
    status: z.string(),
    source: z.string().optional(),
    method: z.string().optional(),
    corpus_size: z.number().optional(),
    sample_size: z.number().optional(),
    recall_at_5: z.number().optional(),
    precision_at_5: z.number().optional(),
    mrr: z.number().optional(),
    sensitive_leaks: z.number().optional(),
    latency: latencySchema.optional(),
  }),
  agents_and_nlu: z.object({
    deterministic_classifier: z.object({
      status: z.string(),
      source: z.string().optional(),
      sample_size: z.number().optional(),
      coverage: z.number().optional(),
      abstention_rate: z.number().optional(),
      covered_accuracy: z.number().optional(),
      overall_accuracy: z.number().optional(),
      latency: latencySchema.optional(),
    }),
    multilingual_nlu: z.object({
      status: z.string(),
      source: z.string().optional(),
      sample_size: z.number().optional(),
      intent_accuracy: z.number().optional(),
      language_accuracy: z.number().optional(),
      latency: latencySchema.optional(),
    }),
  }),
  performance: z.object({
    status: z.string(),
    environment: z.string().optional(),
    health_ready: latencySchema.optional(),
    citizen_register_ms: z.number().optional(),
    draft_create: latencySchema.optional(),
    anonymous_submit_and_track_ms: z.number().optional(),
    error_rate: z.number().optional(),
  }),
  integration_health: z.object({
    overall_status: z.string(),
    integrations_count: z.number(),
    active_alerts: z.number(),
  }),
  known_limitations: z.array(z.string()),
});

export function EvaluationDashboard() {
  const q = useRead("/integrations/evaluation", evaluationSchema);
  const d = q.data;

  return (
    <div className="stack">
      <Panel title="System Evaluation & Readiness">
        <Notice error={q.error} />
        {q.isPending ? (
          <p>Loading recorded evaluation metrics…</p>
        ) : d ? (
          <div className="stack">
            <p className="muted">
              Evaluated at: {d.evaluated_at ?? "Not Evaluated"} · Integration health:{" "}
              <strong>{d.integration_health.overall_status}</strong> ({d.integration_health.integrations_count}{" "}
              monitored, {d.integration_health.active_alerts} active alerts)
            </p>

            <h3>1. Dataset Integrity</h3>
            <p>
              Status: <strong>{d.datasets.status}</strong>
              {d.datasets.source ? ` · Source: ${d.datasets.source}` : ""}
              {d.datasets.import_outcome ? ` · Import outcome: ${d.datasets.import_outcome}` : ""}
            </p>
            {d.datasets.database_counts && (
              <ul>
                {Object.entries(d.datasets.database_counts).map(([k, v]) => (
                  <li key={k}>
                    {k}: <strong>{v}</strong>
                  </li>
                ))}
              </ul>
            )}

            <h3>2. RAG Retrieval Evaluation</h3>
            <p>
              Status: <strong>{d.rag.status}</strong>
              {d.rag.source ? ` · Source: ${d.rag.source}` : ""}
            </p>
            {d.rag.status === "Evaluated" ? (
              <ul>
                <li>Sample size: {d.rag.sample_size} queries against {d.rag.corpus_size} records</li>
                <li>Recall@5: <strong>{d.rag.recall_at_5}</strong> · Precision@5: <strong>{d.rag.precision_at_5}</strong> · MRR: <strong>{d.rag.mrr}</strong></li>
                <li>Sensitive leaks: <strong>{d.rag.sensitive_leaks}</strong></li>
                {d.rag.latency && (
                  <li>Latency: mean {d.rag.latency.mean_ms} ms, P95 {d.rag.latency.p95_ms} ms</li>
                )}
              </ul>
            ) : (
              <p>Not Evaluated</p>
            )}

            <h3>3. Classification & Multilingual NLU</h3>
            <ul>
              <li>
                Deterministic classifier ({d.agents_and_nlu.deterministic_classifier.status}):{" "}
                {d.agents_and_nlu.deterministic_classifier.status === "Evaluated"
                  ? `n=${d.agents_and_nlu.deterministic_classifier.sample_size}, coverage=${d.agents_and_nlu.deterministic_classifier.coverage}, covered accuracy=${d.agents_and_nlu.deterministic_classifier.covered_accuracy}`
                  : "Not Evaluated"}
              </li>
              <li>
                Multilingual NLU ({d.agents_and_nlu.multilingual_nlu.status}):{" "}
                {d.agents_and_nlu.multilingual_nlu.status === "Evaluated"
                  ? `n=${d.agents_and_nlu.multilingual_nlu.sample_size}, intent accuracy=${d.agents_and_nlu.multilingual_nlu.intent_accuracy}, language accuracy=${d.agents_and_nlu.multilingual_nlu.language_accuracy}`
                  : "Not Evaluated"}
              </li>
            </ul>

            <h3>4. API Performance Benchmarks</h3>
            {d.performance.status === "Evaluated" ? (
              <ul>
                <li>Environment: {d.performance.environment}</li>
                {d.performance.health_ready && (
                  <li>/health/ready (n={d.performance.health_ready.sample_size}): mean {d.performance.health_ready.mean_ms} ms, P95 {d.performance.health_ready.p95_ms} ms</li>
                )}
                {d.performance.draft_create && (
                  <li>Draft create (n={d.performance.draft_create.sample_size}): mean {d.performance.draft_create.mean_ms} ms, P95 {d.performance.draft_create.p95_ms} ms</li>
                )}
                <li>Citizen register: {d.performance.citizen_register_ms} ms · Anonymous submit+track: {d.performance.anonymous_submit_and_track_ms} ms · Error rate: {d.performance.error_rate}</li>
              </ul>
            ) : (
              <p>Not Evaluated</p>
            )}

            <h3>5. Known Limitations</h3>
            <ul>
              {d.known_limitations.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          </div>
        ) : null}
      </Panel>
    </div>
  );
}
