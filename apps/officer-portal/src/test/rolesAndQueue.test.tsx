import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { Queue } from "../cases";
import { SlaBoard } from "../desks";

function renderQ(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={qc}>{ui}</QueryClientProvider>
    </MemoryRouter>,
  );
}

const depId = "11111111-1111-4111-8111-111111111111";

describe("Officer queue roles, priority, and empty/error states", () => {
  it("shows access denied state when user lacks permission instead of empty queue", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("Forbidden", { status: 403 })),
    );
    renderQ(<Queue dep={depId} />);
    await screen.findByText(/Access denied for this department or scope/i);
  });

  it("shows priority and escalation columns and clear empty state", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string | URL) => {
        if (String(url).includes("/options")) {
          return Response.json({ categories: [], officers: [] });
        }
        return Response.json({
          counts: { mine: 0, unassigned: 0, actual_breach: 0, pending_pairs: 0, pending_escalations: 0 },
          items: [],
        });
      }),
    );
    renderQ(<Queue dep={depId} view="reviews" />);
    await screen.findByText(/No cases are awaiting intake review in this department/i);
    expect(screen.getByRole("columnheader", { name: "Priority" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Escalation" })).toBeInTheDocument();
  });

  it("renders numeric zero on empty SLA board and retry button on API failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json({ items: [], counts: {}, scope: "authorized_page" })),
    );
    renderQ(<SlaBoard dep={depId} />);
    await screen.findByText(/No visible assessments match this view/i);
    expect(screen.getAllByText("0").length).toBeGreaterThanOrEqual(4);

    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("Service unavailable", { status: 503 })),
    );
    renderQ(<SlaBoard dep={depId} />);
    await screen.findByRole("button", { name: /Retry SLA check/i });
  });

  it("shows Visible grievances total and separate Initial Review count in All grievances mode", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({
          total: 5,
          initial_review_count: 3,
          categories: [],
          counts: { routed: 5, mine: 0, unassigned: 5 },
          items: [
            {
              id: "22222222-2222-4222-8222-222222222222",
              reference: "SAM-TEST-1",
              status: "routed",
              version: 1,
              category: null,
              department: depId,
              department_name: "Water Supply Department",
              created_at: "2026-12-30T10:00:00Z",
              review: false,
              priority: "HIGH",
            },
          ],
        }),
      ),
    );
    renderQ(<Queue dep={depId} allDepartments />);
    await screen.findByText("SAM-TEST-1");
    expect(screen.getByText("Visible grievances")).toBeInTheDocument();
    expect(screen.getByText("Initial Review (unrouted)")).toBeInTheDocument();
    expect(screen.getByText("Water Supply Department")).toBeInTheDocument();
  });

  it("distinguishes API unavailable from access denied and keeps counts as dashes", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/options")) {
          return new Response(JSON.stringify({ categories: [], transfers: [], officers: [] }), { status: 200 });
        }
        return new Response(JSON.stringify({ detail: "Service unavailable" }), { status: 503 });
      }),
    );
    renderQ(<Queue dep={depId} overview />);
    await screen.findByText("Department queue API is currently unavailable. Please retry.");
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(4);
  });
});
