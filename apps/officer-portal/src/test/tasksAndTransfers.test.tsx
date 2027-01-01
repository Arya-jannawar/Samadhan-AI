import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { CaseTasks, defaultWorkKind } from "../departmentTasks";
import { CasePage } from "../cases";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    api: vi.fn(),
  };
});

import { api, ApiError } from "../api";

const DEP_ID = "00000000-0000-4000-8000-000000000001";
const GID = "00000000-0000-4000-8000-000000000002";
const STAFF_ID = "00000000-0000-4000-8000-000000000003";
const CAT_ID = "00000000-0000-4000-8000-000000000004";

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Task defaults, permissions, and transfer options", () => {
  it("defaults pothole grievances to road_repair", () => {
    expect(defaultWorkKind("There is a pothole on Station Road")).toBe("road_repair");
    expect(defaultWorkKind("Water pipeline leakage")).toBe("pipe_repair");
    expect(defaultWorkKind("Streetlight not working")).toBe("streetlight_inspection");
  });

  it("requires supervisor/admin permission to assign tasks", async () => {
    const mockApi = vi.mocked(api);
    mockApi.mockImplementation(async (path: string) => {
      if (path.endsWith("/tasks")) return [];
      return null;
    });

    wrap(<CaseTasks dep={DEP_ID} gid={GID} manage={false} statement="There is a pothole on my road." />);
    await screen.findByText(/A department supervisor or administrator is required to assign department tasks/i);
    expect(screen.queryByRole("button", { name: "Assign task" })).toBeNull();
  });

  it("shows success only after task API confirms and handles permission error", async () => {
    let fail = false;
    const mockApi = vi.mocked(api);
    mockApi.mockImplementation(async (path: string, _schema: unknown, opts?: { method?: string }) => {
      if (path.endsWith("/tasks") && !opts?.method) return [];
      if (path === "/casework/access") {
        return { departments: [{ id: DEP_ID, name: "Public Works Department", assign: true }], admin: false, audit: false };
      }
      if (path.endsWith("/options")) {
        return { categories: [], transfers: [], officers: [{ id: STAFF_ID, name: "Duty Officer", priority_tier: "low", role_label: "Duty Officer" }] };
      }
      if (path.endsWith("/tasks") && opts?.method === "POST") {
        if (fail) throw new ApiError(403);
        return {
          id: "00000000-0000-4000-8000-000000000099",
          grievance: GID,
          department: DEP_ID,
          owner: STAFF_ID,
          kind: "road_repair",
          status: "pending",
          deadline: "2026-12-31T18:00:00Z",
          version: 1,
          dependencies: [],
          ready: true,
        };
      }
      return null;
    });

    wrap(<CaseTasks dep={DEP_ID} gid={GID} manage={true} priority="MEDIUM" statement="There is a pothole on my road." />);
    const workSelect = (await screen.findByLabelText("Work needed")) as HTMLSelectElement;
    expect(workSelect.value).toBe("road_repair");

    fireEvent.change(await screen.findByLabelText("Task owner"), { target: { value: STAFF_ID } });
    fireEvent.change(screen.getByLabelText("Due (local time)"), { target: { value: "2026-12-31T18:00" } });
    fireEvent.click(screen.getByRole("button", { name: "Assign task" }));

    await screen.findByText("Department task assigned.");

    fail = true;
    fireEvent.click(screen.getByRole("button", { name: "Assign task" }));
    await screen.findByText(/A department supervisor or administrator with access to both departments is required/i);
  });

  it("explains and disables transfer when no authorized destinations are available", async () => {
    const mockApi = vi.mocked(api);
    mockApi.mockImplementation(async (path: string) => {
      if (path.includes(`/cases/${GID}?`)) {
        return {
          id: GID,
          reference: "SAM-POTHOLE-01",
          status: "routed",
          version: 1,
          category: CAT_ID,
          department: DEP_ID,
          created_at: "2026-12-31T08:00:00Z",
          review: false,
          priority: "MEDIUM",
          statement: "There is a pothole on my road.",
          locality: "Nanded",
          taluka: "Nanded",
          assignee: null,
          events: [],
          history: [],
          pending_escalations: [],
        };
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

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={[`/cases/${GID}`]}>
          <Routes>
            <Route
              path="/cases/:id"
              element={<CasePage dep={DEP_ID} departmentName="Public Works Department" manage={true} audit={false} />}
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const decisionSelect = await screen.findByLabelText("Decision");
    fireEvent.change(decisionSelect, { target: { value: "transfer" } });

    await waitFor(() =>
      expect(screen.getByText(/No authorized destination departments are available for transfer/i)).toBeTruthy(),
    );
    expect((screen.getByLabelText("Destination department and category") as HTMLSelectElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Record decision" }) as HTMLButtonElement).disabled).toBe(true);
  });
});
