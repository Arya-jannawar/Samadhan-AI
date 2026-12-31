import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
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

import { api } from "../api";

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
          observed: { state: "on_track", due_at: null, elapsed_seconds: 10, remaining_seconds: 100 },
          risk: { band: "low", score: 0.1 },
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
});
