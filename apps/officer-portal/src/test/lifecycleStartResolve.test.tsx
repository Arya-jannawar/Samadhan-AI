import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { CasePage } from "../cases";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    api: vi.fn(),
    session: {
      get: () => ({ id: "00000000-0000-4000-8000-000000000003", email: "officer@samadhan.example", display_name: "Duty Officer" }),
      subscribe: () => () => {},
      login: vi.fn(),
      logout: vi.fn(),
    },
  };
});

import { api, ApiError, cache } from "../api";

const DEP_ID = "00000000-0000-4000-8000-000000000001";
const GID = "00000000-0000-4000-8000-000000000002";
const STAFF_ID = "00000000-0000-4000-8000-000000000003";
const CAT_ID = "00000000-0000-4000-8000-000000000004";

describe("Officer lifecycle: start unassigned routed case -> resolve", () => {
  it("allows starting an unassigned routed case and then submitting a resolution", async () => {
    let status = "routed";
    let assignee: string | null = null;
    let version = 1;
    const mockApi = vi.mocked(api);
    mockApi.mockImplementation(async (path: string, _schema: unknown, opts?: { method?: string; body?: unknown }) => {
      const body = opts?.body as Record<string, unknown> | undefined;
      if (path.includes(`/cases/${GID}?`)) {
        return {
          id: GID,
          reference: "SAM-FLOW-01",
          status,
          version,
          category: CAT_ID,
          department: DEP_ID,
          created_at: "2026-12-31T08:00:00Z",
          review: false,
          priority: "MEDIUM",
          statement: "There is a pothole on my road.",
          locality: "Nanded",
          taluka: "Nanded",
          assignee,
          events: [],
          history: [],
          pending_escalations: [],
        };
      }
      if (path.endsWith("/decisions") && opts?.method === "POST") {
        if (body?.action === "start") {
          status = "in_progress";
          assignee = STAFF_ID;
          version = 3;
          return { id: GID, reference: "SAM-FLOW-01", status, version, category: CAT_ID, department: DEP_ID, created_at: "2026-12-31T08:00:00Z", review: false };
        }
        if (body?.action === "resolve") {
          status = "resolved";
          version = 4;
          return { id: GID, reference: "SAM-FLOW-01", status, version, category: CAT_ID, department: DEP_ID, created_at: "2026-12-31T08:00:00Z", review: false };
        }
      }
      if (path.endsWith("/options")) {
        return { categories: [{ id: CAT_ID, name: "Potholes" }], transfers: [], officers: [{ id: STAFF_ID, name: "Duty Officer" }] };
      }
      if (path.endsWith("/sla")) {
        return {
          observed: { state: "on_track", deadline: null, elapsed_seconds: 10, remaining_seconds: 100 },
          risk: { band: "low", score: 0.1, factors: {} }, history: null,
        };
      }
      if (path.endsWith("/history") || path.endsWith("/duplicates")) return [];
      if (path.endsWith("/proposals")) return { items: [], suggested: [] };
      if (path.endsWith("/recommendations")) return { state: "unavailable", items: [] };
      return null;
    });

    cache.clear();
    render(
      <QueryClientProvider client={cache}>
        <MemoryRouter initialEntries={[`/cases/${GID}`]}>
          <Routes>
            <Route path="/cases/:id" element={<CasePage dep={DEP_ID} departmentName="Public Works" manage={false} audit={false} />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const decisionSelect = await screen.findByLabelText("Decision");
    expect(screen.getByRole("option", { name: "Start investigation" })).toBeTruthy();

    fireEvent.change(decisionSelect, { target: { value: "start" } });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Record decision" }));

    await waitFor(() =>
      expect(mockApi).toHaveBeenCalledWith(
        expect.stringContaining("/decisions"),
        expect.anything(),
        expect.objectContaining({ method: "POST", body: expect.objectContaining({ action: "start", version: 1 }) }),
      ),
    );
  });

  it("shows task-incomplete guidance instead of version conflict, preserves note on genuine version conflict, and shows resolution confirmation", async () => {
    let version = 3;
    let status = "in_progress";
    let mode: "task_blocked" | "version_conflict" | "succeed" = "task_blocked";
    const mockApi = vi.mocked(api);
    mockApi.mockImplementation(async (path: string, _schema: unknown, opts?: { method?: string; body?: unknown }) => {
      if (path.includes(`/cases/${GID}?`)) {
        return {
          id: GID,
          reference: "SAM-FLOW-02",
          status,
          version,
          category: CAT_ID,
          department: DEP_ID,
          created_at: "2026-12-31T08:00:00Z",
          review: false,
          human_review_required: false,
          statement: "Water pipeline leakage",
          locality: "Nanded",
          taluka: "Nanded",
          assignee: STAFF_ID,
          events: [{ at: "2026-12-31T08:00:00Z", status }],
          history: [],
        };
      }
      if (path.includes("/options")) {
        return {
          categories: [{ id: CAT_ID, name: "Pipeline leakage" }],
          officers: [{ id: STAFF_ID, name: "Duty Officer", role_label: "Duty Officer" }],
          transfers: [],
        };
      }
      if (path.endsWith("/decisions") && opts?.method === "POST") {
        if (mode === "task_blocked") {
          throw new ApiError(
            409,
            "department_tasks_incomplete",
            "Complete the Pipe repair task under Department tasks before submitting a resolution.",
          );
        }
        if (mode === "version_conflict") {
          version = 4;
          throw new ApiError(409, "case_conflict", "Refresh the case before continuing");
        }
        version = 5;
        status = "resolved";
        return { id: GID, reference: "SAM-FLOW-02", status, version };
      }
      if (path.endsWith("/tasks")) return [];
      if (path.endsWith("/field-reviews")) return [];
      if (path.endsWith("/evidence")) return { before: null, after: null, before_requested: false, reviews: [] };
      if (path.endsWith("/recommendations")) return { state: "unavailable", items: [] };
      return null;
    });

    cache.clear();
    render(
      <QueryClientProvider client={cache}>
        <MemoryRouter initialEntries={[`/cases/${GID}`]}>
          <Routes>
            <Route path="/cases/:id" element={<CasePage dep={DEP_ID} departmentName="Water Supply" manage={false} audit={false} />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const decisionSelect = await screen.findByLabelText("Decision");
    fireEvent.change(decisionSelect, { target: { value: "resolve" } });
    const noteBox = screen.getByLabelText("Resolution for citizen") as HTMLTextAreaElement;
    fireEvent.change(noteBox, { target: { value: "Replaced broken pipe" } });
    const checkbox = screen.getByRole("checkbox") as HTMLInputElement;
    fireEvent.click(checkbox);
    fireEvent.click(screen.getByRole("button", { name: "Record decision" }));

    // 1. Open task 409 shows specific task guidance, NOT "The case changed"
    await screen.findByText("Complete the Pipe repair task under Department tasks before submitting a resolution.");
    expect(screen.getByRole("link", { name: "Go to Department tasks" }).getAttribute("href")).toBe("#department-tasks");
    expect(screen.queryByText(/The case changed/)).toBeNull();

    // 2. Genuine 409 case_conflict refreshes version, clears confirmation, and preserves note
    mode = "version_conflict";
    fireEvent.click(screen.getByRole("button", { name: "Record decision" }));

    await screen.findByText("The case changed. Review the current record before deciding.");
    await screen.findByText(/Updated to version 4\. Your note is preserved/);
    expect((screen.getByLabelText("Resolution for citizen") as HTMLTextAreaElement).value).toBe("Replaced broken pipe");
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(false);

    // 3. Re-confirming on version 4 succeeds and shows citizen-acceptance pending notice
    mode = "succeed";
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Record decision" }));

    await screen.findByText("Resolution recorded. Case status is now Resolved; citizen acceptance is pending before the case closes.");
  });

  it("shows Start task -> Mark complete on owned Pipe repair task and explains owner when another officer owns it", async () => {
    vi.stubEnv("VITE_PHASE10_LAB", "true");
    vi.stubEnv("VITE_AUTOMATION_LAB", "false");
    let taskStatus: "pending" | "active" | "completed" = "pending";
    let taskVersion = 1;
    let taskOwner = STAFF_ID;
    const TASK_ID = "00000000-0000-4000-8000-000000000099";
    const OTHER_ID = "00000000-0000-4000-8000-000000000088";
    const mockApi = vi.mocked(api);
    mockApi.mockImplementation(async (path: string, _schema: unknown, opts?: { method?: string; body?: unknown }) => {
      if (path.includes(`/cases/${GID}?`)) {
        return {
          id: GID,
          reference: "SAM-FLOW-03",
          status: "in_progress",
          version: 3,
          category: CAT_ID,
          department: DEP_ID,
          created_at: "2026-12-31T08:00:00Z",
          review: false,
          human_review_required: false,
          statement: "Water pipeline leakage",
          locality: "Nanded",
          taluka: "Nanded",
          assignee: STAFF_ID,
          events: [{ at: "2026-12-31T08:00:00Z", status: "in_progress" }],
          history: [],
        };
      }
      if (path === "/casework/access") {
        return { departments: [{ id: DEP_ID, name: "Water Supply", assign: false }], can_view_all: false };
      }
      if (path.includes("/options")) {
        return {
          categories: [{ id: CAT_ID, name: "Pipeline leakage" }],
          officers: [
            { id: STAFF_ID, name: "Duty Officer", role_label: "Duty Officer" },
            { id: OTHER_ID, name: "Department Supervisor", role_label: "Department Supervisor" },
          ],
          transfers: [],
        };
      }
      if (path.endsWith("/tasks")) {
        return [
          {
            id: TASK_ID,
            grievance: GID,
            department: DEP_ID,
            owner: taskOwner,
            kind: "pipe_repair",
            status: taskStatus,
            deadline: "2026-12-31T18:00:00Z",
            version: taskVersion,
            dependencies: [],
            ready: true,
          },
        ];
      }
      if (path === `/casework/tasks/${TASK_ID}/decision` && opts?.method === "POST") {
        const body = opts.body as { action: string };
        if (body.action === "start") {
          taskStatus = "active";
          taskVersion = 2;
        } else if (body.action === "complete") {
          taskStatus = "completed";
          taskVersion = 3;
        }
        return {
          id: TASK_ID,
          grievance: GID,
          department: DEP_ID,
          owner: taskOwner,
          kind: "pipe_repair",
          status: taskStatus,
          deadline: "2026-12-31T18:00:00Z",
          version: taskVersion,
          dependencies: [],
          ready: true,
        };
      }
      if (path.endsWith("/field-reviews")) return [];
      if (path.endsWith("/evidence")) return { before: null, after: null, before_requested: false, reviews: [] };
      if (path.endsWith("/recommendations")) return { state: "unavailable", items: [] };
      return null;
    });

    cache.clear();
    const { rerender } = render(
      <QueryClientProvider client={cache}>
        <MemoryRouter initialEntries={[`/cases/${GID}`]}>
          <Routes>
            <Route path="/cases/:id" element={<CasePage dep={DEP_ID} departmentName="Water Supply" manage={false} audit={false} />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const startBtn = await screen.findByRole("button", { name: "Start task" });
    expect(screen.getByText(/Department: Water Supply · Owner: Duty Officer/)).toBeTruthy();
    fireEvent.click(startBtn);

    const completeBtn = await screen.findByRole("button", { name: "Mark complete" });
    fireEvent.click(completeBtn);

    await waitFor(() => expect(screen.queryByRole("button", { name: "Mark complete" })).toBeNull());

    // When another officer owns the pending task, show who must act
    taskOwner = OTHER_ID;
    taskStatus = "pending";
    taskVersion = 1;
    await cache.invalidateQueries();
    rerender(
      <QueryClientProvider client={cache}>
        <MemoryRouter initialEntries={[`/cases/${GID}`]}>
          <Routes>
            <Route path="/cases/:id" element={<CasePage dep={DEP_ID} departmentName="Water Supply" manage={false} audit={false} />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await screen.findByText(/Assigned to Department Supervisor\. Only the assigned task owner can start and complete this task/);
  });
});
