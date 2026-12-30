import { z } from "zod";
import { Button } from "./components/ui/button";
import { api } from "./api";
import { Notice, Panel, useAction, useRead } from "./ui";

const integrationCardSchema = z.object({
  key: z.string(),
  name: z.string(),
  status: z.string(),
  configured: z.boolean(),
  latency_ms: z.number().nullable(),
  last_success_at: z.number().nullable(),
  last_failure_at: z.number().nullable(),
  error_category: z.string().nullable(),
  recovery_status: z.string(),
  details: z.record(z.string(), z.unknown()),
});

const alertSchema = z.object({
  id: z.string(),
  integration: z.string(),
  severity: z.string(),
  message: z.string(),
  resolved_at: z.number().nullable(),
  created_at: z.number(),
});

const failedJobSchema = z.object({
  id: z.string(),
  integration: z.string(),
  job_type: z.string(),
  grievance_id: z.string().nullable(),
  failure_category: z.string().nullable(),
  retry_count: z.number(),
  next_retry_at: z.number(),
  eligible_for_retry: z.boolean(),
  status: z.string(),
  created_at: z.number(),
});

const dashboardSchema = z.object({
  overall_status: z.string(),
  updated_at: z.number(),
  integrations: z.array(integrationCardSchema),
  alerts: z.array(alertSchema),
  failed_jobs: z.array(failedJobSchema),
  notification_stats: z.record(z.string(), z.number()),
});

export function IntegrationManagement() {
  const { act, busy, error: actionError } = useAction();
  const q = useRead("/integrations/dashboard", dashboardSchema);

  function runAction(path: string) {
    void act(async () => {
      await api(path, z.unknown(), { method: "POST" });
    });
  }

  return (
    <>
      <div className="officer-heading">
        <div>
          <h1>Integration Management</h1>
          <p>Live health diagnostics, deduplicated alerts, and controlled recovery for backend integrations.</p>
        </div>
        <div className="row gap-2">
          <Button variant="ghost" disabled={busy} onClick={() => void q.refetch()}>
            Refresh
          </Button>
          <Button variant="primary" disabled={busy} onClick={() => runAction("/integrations/recover")}>
            Recover stalled jobs
          </Button>
        </div>
      </div>

      <Notice error={q.error || actionError} />

      {q.isPending ? (
        <Panel title="System health">Loading integration diagnostics…</Panel>
      ) : q.data ? (
        <>
          <Panel title={`Overall status: ${q.data.overall_status.toUpperCase()}`}>
            <p className="mb-3">
              Last updated: {new Date(q.data.updated_at * 1000).toLocaleString()} · Notification outbox:{" "}
              {Object.entries(q.data.notification_stats)
                .map(([k, v]) => `${k}=${v}`)
                .join(", ")}
            </p>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Integration</th>
                    <th>Configured</th>
                    <th>Status</th>
                    <th>Latency</th>
                    <th>Error</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {q.data.integrations.map((card) => (
                    <tr key={card.key}>
                      <td><strong>{card.name}</strong></td>
                      <td>{card.configured ? "Yes" : "No"}</td>
                      <td>{card.status}</td>
                      <td>{card.latency_ms !== null ? `${card.latency_ms} ms` : "—"}</td>
                      <td>{card.error_category ?? "—"}</td>
                      <td>
                        <Button
                          variant="ghost"
                          disabled={busy}
                          onClick={() => runAction(`/integrations/${card.key}/probe`)}
                        >
                          Probe
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel title="Integration alerts">
            {!q.data.alerts.length ? (
              <p>No active or recent integration alerts.</p>
            ) : (
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Severity</th>
                      <th>Integration</th>
                      <th>Message</th>
                      <th>State</th>
                    </tr>
                  </thead>
                  <tbody>
                    {q.data.alerts.map((a) => (
                      <tr key={a.id}>
                        <td>{a.severity.toUpperCase()}</td>
                        <td>{a.integration}</td>
                        <td>{a.message}</td>
                        <td>{a.resolved_at ? "Resolved" : "Active"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title="Failed & blocked jobs">
            {!q.data.failed_jobs.length ? (
              <p>No failed or blocked jobs.</p>
            ) : (
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Job ID</th>
                      <th>Channel</th>
                      <th>Type</th>
                      <th>Status</th>
                      <th>Failure</th>
                      <th>Retries</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {q.data.failed_jobs.map((job) => (
                      <tr key={job.id}>
                        <td><code>{job.id.slice(0, 8)}</code></td>
                        <td>{job.integration}</td>
                        <td>{job.job_type}</td>
                        <td>{job.status}</td>
                        <td>{job.failure_category ?? "—"}</td>
                        <td>{job.retry_count}</td>
                        <td className="row gap-2">
                          {job.eligible_for_retry && (
                            <Button
                              variant="ghost"
                              disabled={busy}
                              onClick={() => runAction(`/integrations/jobs/${job.id}/retry`)}
                            >
                              Retry
                            </Button>
                          )}
                          <Button
                            variant="ghost"
                            disabled={busy}
                            onClick={() => runAction(`/integrations/jobs/${job.id}/cancel`)}
                          >
                            Cancel
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </>
      ) : null}
    </>
  );
}
