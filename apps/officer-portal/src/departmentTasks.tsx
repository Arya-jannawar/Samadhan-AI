import { useState } from "react";
import { Link } from "react-router-dom";
import { z } from "zod";
import { api, ApiError, session } from "./api";
import { access, options } from "./contracts";
import { Button } from "./components/ui/button";
import { Notice, Pager, Panel, stamp, useAction, useRead } from "./ui";

const task = z.object({
  id: z.uuid(), grievance: z.uuid(), department: z.uuid(), owner: z.uuid(),
  kind: z.string(), status: z.enum(["pending", "active", "completed", "intervention"]),
  deadline: z.string(), version: z.number().int(), dependencies: z.uuid().array(), ready: z.boolean(),
});
type Task = z.infer<typeof task>;
const kinds = {
  pipe_repair: "Pipe repair",
  road_repair: "Road repair",
  streetlight_inspection: "Streetlight inspection",
  site_inspection: "Site inspection",
};

export function defaultWorkKind(
  statement?: string | null,
  departmentName?: string | null,
): keyof typeof kinds {
  const text = `${statement ?? ""} ${departmentName ?? ""}`.toLocaleLowerCase();
  if (/(pothole|road|footpath|bridge|pavement|public works)/.test(text)) {
    return "road_repair";
  }
  if (/(streetlight|street light|lamp|electricity|power)/.test(text)) {
    return "streetlight_inspection";
  }
  if (/(water|pipe|leak|sewage|drain)/.test(text)) {
    return "pipe_repair";
  }
  return "site_inspection";
}

function label(row: Task) {
  return kinds[row.kind as keyof typeof kinds] ?? row.kind;
}

function TaskRow({ row, departmentName, ownerName }: { row: Task; departmentName?: string; ownerName?: string }) {
  const statusText =
    row.status === "intervention"
      ? "Senior intervention required"
      : row.status === "pending"
        ? row.ready
          ? "Ready to start"
          : "Waiting for prerequisites"
        : row.status === "active"
          ? "In progress"
          : "Completed";
  return (
    <div>
      <p>
        <strong>{label(row)}</strong>{" · "}
        {statusText}{" · "}
        Due {stamp(row.deadline, "en")}
      </p>
      {(departmentName || ownerName) && (
        <p className="muted">
          {departmentName ? `Department: ${departmentName}` : ""}
          {departmentName && ownerName ? " · " : ""}
          {ownerName ? `Owner: ${ownerName}` : ""}
        </p>
      )}
    </div>
  );
}

function TaskScope({ department, setDepartment, owner, setOwner, priority }: {
  department: string; setDepartment: (id: string) => void;
  owner: string; setOwner: (id: string) => void;
  priority?: string;
}) {
  const scope = useRead("/casework/access", access);
  const directory = useRead("/casework/departments/" + department + "/options", options, !!department);
  const isUrgent = ["HIGH", "CRITICAL"].includes((priority ?? "").toUpperCase());
  const recommended = directory.data?.officers.find((o) =>
    isUrgent ? o.priority_tier === "high" : o.priority_tier === "low",
  );
  return <>
    <label>Department
      <select required value={department} onChange={(event) => {
        setDepartment(event.target.value);
        setOwner("");
      }}>
        <option value="">Select a department</option>
        {scope.data?.departments.filter(dep => dep.assign).map(dep =>
          <option key={dep.id} value={dep.id}>{dep.name}</option>)}
      </select>
    </label>
    <label>Task owner
      <select required value={owner} onChange={event => setOwner(event.target.value)}>
        <option value="">Select an officer</option>
        {directory.data?.officers.map(officer =>
          <option key={officer.id} value={officer.id}>
            {officer.role_label ? `${officer.name} (${officer.role_label})` : officer.name}
          </option>)}
      </select>
    </label>
    {recommended && (
      <p className="muted" role="status">
        Priority: <strong>{priority ?? "MEDIUM"}</strong> — Recommended:{" "}
        <strong>{recommended.name}</strong>
      </p>
    )}
  </>;
}

export function CaseTasks({ dep, gid, manage, priority, statement }: {
  dep: string; gid: string; manage: boolean; priority?: string; statement?: string | null;
}) {
  const result = useRead("/casework/departments/" + dep + "/cases/" + gid + "/tasks", task.array());
  const scope = useRead("/casework/access", access);
  const directory = useRead("/casework/departments/" + dep + "/options", options, !!dep);
  const action = useAction();
  const taskAction = useAction();
  const currentUserId = session.get()?.id;
  const [kind, setKind] = useState<keyof typeof kinds>(() => defaultWorkKind(statement));
  const [department, setDepartment] = useState(dep);
  const [owner, setOwner] = useState("");
  const [deadline, setDeadline] = useState("");
  const [dependencies, setDependencies] = useState<string[]>([]);
  const [successMsg, setSuccessMsg] = useState("");
  const assignableDeps = scope.data?.departments.filter((d) => d.assign) ?? [];
  const taskError =
    action.error instanceof ApiError
      ? action.error.status === 403 || action.error.status === 404
        ? "A department supervisor or administrator with access to both departments is required to assign this task."
        : action.error.status === 409
          ? "Task cannot be created in the current case state. Refresh and try again."
          : action.error.status === 422
            ? "Check the selected work type, owner, and due date."
            : undefined
      : undefined;
  return <Panel title="Department tasks">
    <Notice error={result.error} />
    <Notice error={taskAction.error} />
    {result.data?.length === 0 && <p>No department tasks have been assigned.</p>}
    {result.data?.map(row => {
      const depName = scope.data?.departments.find(d => d.id === row.department)?.name ?? row.department;
      const ownerName = directory.data?.officers.find(o => o.id === row.owner)?.name ?? "Assigned officer";
      const isOwner = Boolean(currentUserId && row.owner === currentUserId);
      const decision = row.status === "active" ? "complete" : row.status === "intervention" ? "resume" : "start";
      return (
        <article key={row.id} id={"task-" + row.id}>
          <TaskRow row={row} departmentName={depName} ownerName={ownerName} />
          {row.status !== "completed" && isOwner && (
            <div>
              <Button
                type="button"
                disabled={taskAction.busy || taskAction.uncertain || (decision === "start" && !row.ready)}
                onClick={() => void taskAction.act(() => api("/casework/tasks/" + row.id + "/decision", task, {
                  method: "POST",
                  body: { action: decision, version: row.version },
                }).then(() => undefined))}
              >
                {decision === "complete" ? "Mark complete" : decision === "resume" ? "Release for work" : "Start task"}
              </Button>
              {decision === "start" && !row.ready && (
                <span className="muted"> Waiting for prerequisite tasks to complete.</span>
              )}
              {" "}
              <Link to="/officer/work-orders">Open in Work orders</Link>
            </div>
          )}
          {row.status !== "completed" && !isOwner && (
            <p className="muted" role="status">
              Assigned to {ownerName}. Only the assigned task owner can start and complete this task (or a supervisor can hand it off in <Link to="/officer/work-orders">Work orders</Link>).
            </p>
          )}
        </article>
      );
    })}
    {!manage && (
      <p className="muted" role="status">
        A department supervisor or administrator is required to assign department tasks.
      </p>
    )}
    {manage && scope.isSuccess && assignableDeps.length === 0 && (
      <p className="muted" role="status">
        A department supervisor or administrator with assignment permission is required to assign tasks.
      </p>
    )}
    {manage && result.data && (!scope.isSuccess || assignableDeps.length > 0) && <form onSubmit={(event) => {
      event.preventDefault();
      setSuccessMsg("");
      void action.act(async () => {
        await api("/casework/cases/" + gid + "/tasks", task, {
          method: "POST", body: {
            kind, department, owner, deadline: new Date(deadline).toISOString(), dependencies,
          },
        });
        setDependencies([]);
        setSuccessMsg("Department task assigned.");
      });
    }}>
      <label>Work needed
        <select value={kind} onChange={event => setKind(event.target.value as keyof typeof kinds)}>
          {Object.entries(kinds).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select>
      </label>
      <TaskScope {...{ department, setDepartment, owner, setOwner, priority }} />
      <label>Due (local time)<input type="datetime-local" required value={deadline}
        onChange={event => setDeadline(event.target.value)} /></label>
      {result.data.length > 0 && <fieldset>
        <legend>Wait for these tasks</legend>
        {result.data.map((row, index) => <label className="check" key={row.id}>
          <input type="checkbox" checked={dependencies.includes(row.id)} onChange={event =>
            setDependencies(current => event.target.checked ? [...current, row.id] : current.filter(id => id !== row.id))
          } />{index + 1}. {label(row)}
        </label>)}
      </fieldset>}
      {taskError ? <p role="alert" className="notice">{taskError}</p> : <Notice error={action.error} />}
      {successMsg && <p role="status" className="notice">{successMsg}</p>}
      <Button disabled={action.busy || action.uncertain}>Assign task</Button>
    </form>}
  </Panel>;
}

function AssignedTask({ row }: { row: Task }) {
  const action = useAction();
  const [history, showHistory] = useState(false);
  const [transfer, showTransfer] = useState(false);
  const [department, setDepartment] = useState("");
  const [owner, setOwner] = useState("");
  const [senior, setSenior] = useState("");
  const staff = useRead("/casework/departments/" + row.department + "/options", options, transfer);
  const url = "/casework/tasks/" + row.id;
  const events = useRead(url + "/history", z.array(z.object({
    version: z.number(), action: z.string(), department: z.uuid(), requested_department: z.uuid().nullable(),
  })), history);
  const decision = row.status === "active" ? "complete" : row.status === "intervention" ? "resume" : "start";
  return <article>
    <TaskRow row={row} />
    <Notice error={action.error} />
    {row.status !== "completed" && <Button
      disabled={action.busy || action.uncertain || (decision === "start" && !row.ready)}
      onClick={() => void action.act(() => api(url + "/decision", task, {
        method: "POST", body: { action: decision, version: row.version },
      }).then(() => undefined))}
    >{decision === "complete" ? "Mark complete" : decision === "resume" ? "Release for work" : "Start task"}</Button>}
    {row.status === "pending" && <Button onClick={() => showTransfer(!transfer)}>Hand off task</Button>}
    {transfer && row.status === "pending" && <form onSubmit={event => {
      event.preventDefault();
      void action.act(async () => {
        await api(url + "/handoff", task, { method: "POST", body: {
          version: row.version, department, owner, senior: senior || null,
        } });
        showTransfer(false);
      });
    }}>
      <TaskScope {...{ department, setDepartment, owner, setOwner }} />
      <label>Senior officer if a loop is found
        <select value={senior} onChange={event => setSenior(event.target.value)}>
          <option value="">Select a senior officer</option>
          {staff.data?.officers.map(officer => <option key={officer.id} value={officer.id}>{officer.name}</option>)}
        </select>
      </label>
      <Button disabled={action.busy || action.uncertain}>Confirm hand-off</Button>
    </form>}
    <Button onClick={() => showHistory(!history)}>{history ? "Hide task history" : "Show task history"}</Button>
    {history && <>
      <Notice error={events.error} />
      <ol>{events.data?.map((event, idx) => <li key={`${row.id}-${event.version}-${event.action}-${idx}`}>
        {event.action.replaceAll("_", " ")} · {event.department}
        {event.requested_department && event.requested_department !== event.department
          && " · Requested " + event.requested_department}
      </li>)}</ol>
    </>}
  </article>;
}

export function MyDepartmentTasks({ dep }: { dep: string }) {
  const [page, setPage] = useState(0);
  const result = useRead("/casework/departments/" + dep + "/my-tasks?offset=" + (page * 25), task.array());
  return <Panel title="My department tasks">
    <Notice error={result.error} />
    {result.data?.length === 0 && <p>No assigned tasks on this page.</p>}
    {result.data?.map(row => <AssignedTask row={row} key={row.id} />)}
    <Pager page={page} set={setPage} more={result.data?.length === 25} />
  </Panel>;
}
