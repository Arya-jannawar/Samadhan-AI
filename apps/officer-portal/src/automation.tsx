import { Button } from "./components/ui/button";
import { useState } from "react";
import { z } from "zod";
import { api } from "./api";
import { Notice, Panel, pretty, useAction, useRead } from "./ui";

const proposal = z.object({
  id: z.uuid(),
  request_id: z.uuid().optional(),
  kind: z.enum(["start", "resolve", "work_order", "route", "assign"]),
  target_id: z.uuid().nullable(),
  state: z.enum(["awaiting_approval", "succeeded", "rejected"]),
  version: z.number().int(),
  simulated: z.boolean(),
});
const notice = z.object({
  id: z.uuid(),
  kind: z.string(),
  status: z.enum(["pending", "failed", "simulated"]),
  attempts: z.number().int().min(0).max(3),
});
const data = z.object({
  proposals: proposal.array(),
  notifications: notice.array(),
  provider: z.enum(["disabled", "fictional_transport"]),
  suggested: z.array(z.enum(["start", "resolve", "work_order"])),
});
export function Automation({
  dep,
  gid,
  version,
  status,
  assigned,
  manage,
}: {
  dep: string;
  gid: string;
  version: number;
  status: string;
  assigned: boolean;
  manage: boolean;
}) {
  const path = "/automation/departments/" + dep + "/cases/" + gid,
    q = useRead(path, data),
    action = useAction();
  const [note, setNote] = useState("");
  const [requestId, setRequestId] = useState<string>();
  const receipt = useRead(
    path + "/requests/" + requestId,
    proposal,
    action.uncertain && !!requestId,
  );
  if (!q.data) return <Notice error={q.error} />;
  const blocked = action.busy || action.uncertain;
  return (
    <Panel title="Action review and simulated delivery">
      <p>
        {q.data.provider === "disabled"
          ? "External provider disabled"
          : "Fictional provider transport"}
      </p>
      <Notice error={action.error} />
      {action.uncertain && (
        <p role="status">
          {receipt.data
            ? "Recorded proposal state · " + pretty(receipt.data.state) + ". "
            : "Check the recorded outcome before continuing. "}
          Refresh the case before taking another action.
        </p>
      )}
      {assigned &&
        (status === "routed" ||
          status === "reopened" ||
          status === "in_progress") &&
        q.data.suggested.map((kind) => (
          <Button
            key={kind}
            disabled={blocked}
            onClick={() =>
              void action.act(async () => {
                const request_id = crypto.randomUUID();
                setRequestId(request_id);
                await api(path + "/proposals", proposal, {
                  method: "POST",
                  body: { kind, version, request_id },
                });
              })
            }
          >
            Propose{" "}
            {kind === "work_order" ? "simulated work order" : pretty(kind)}
          </Button>
        ))}
      {q.data.proposals.map((p) => (
        <article key={p.id}>
          <strong>
            {p.simulated ? "Simulated work order" : pretty(p.kind)}
          </strong>{" "}
          · {pretty(p.state)} · v{p.version}{" "}
          {p.target_id && <span>Target {p.target_id}</span>}
          {p.state === "awaiting_approval" &&
            (assigned ||
              p.kind === "route" ||
              (p.kind === "assign" && manage)) &&
            p.version === version && (
              <>
                {["resolve", "route"].includes(p.kind) && (
                  <label>
                    Decision note
                    <textarea
                      maxLength={2000}
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                    />
                  </label>
                )}
                {(["approve", "reject"] as const).map((decision) => (
                  <Button
                    key={decision}
                    disabled={
                      blocked ||
                      (decision === "approve" &&
                        ["resolve", "route"].includes(p.kind) &&
                        !note.trim())
                    }
                    onClick={() =>
                      void action.act(async () => {
                        setRequestId(p.request_id);
                        await api(path + "/proposals/" + p.id, proposal, {
                          method: "POST",
                          body: {
                            decision,
                            expected_version: p.version,
                            resolution_note:
                              decision === "approve" &&
                              ["resolve", "route"].includes(p.kind)
                                ? note.trim()
                                : null,
                          },
                        });
                      })
                    }
                  >
                    {decision === "approve"
                      ? "Approve proposal"
                      : "Reject proposal"}
                  </Button>
                ))}
              </>
            )}
        </article>
      ))}
      <h3>Simulated notifications</h3>
      {q.data.notifications.map((n) => (
        <p key={n.id}>
          {pretty(n.kind)} · {pretty(n.status)}{" "}
          {n.status === "failed" && <span>Attempts {n.attempts}/3 </span>}
          {manage && n.status !== "simulated" && n.attempts < 3 && (
            <Button
              disabled={blocked}
              onClick={() =>
                void action.act(async () => {
                  setRequestId(undefined);
                  await api(
                    path + "/notifications/" + n.id + "/simulate",
                    z.object({ status: z.enum(["simulated", "failed"]) }),
                    { method: "POST" },
                  );
                })
              }
            >
              Simulate delivery
            </Button>
          )}
        </p>
      ))}
    </Panel>
  );
}
