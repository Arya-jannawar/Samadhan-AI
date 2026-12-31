import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { Intake, IntakeReview } from "../operations";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    api: vi.fn(),
  };
});

import { api } from "../api";

const CASE_ID = "00000000-0000-4000-8000-000000000010";
const CAT_ID = "00000000-0000-4000-8000-000000000020";
const DEP_ID = "00000000-0000-4000-8000-000000000030";
const STAFF_ID = "00000000-0000-4000-8000-000000000040";

function renderIntake(initialPath = "/intake") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/intake" element={<Intake />} />
          <Route path="/intake/:id" element={<IntakeReview />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Initial review navigation, privacy masking, and routing", () => {
  it("opens review detail from case reference link, preserves privacy, and returns to Initial review after routing", async () => {
    let routed = false;
    const mockApi = vi.mocked(api);
    mockApi.mockImplementation(async (path: string, _schema: unknown, opts?: { method?: string }) => {
      if (path.startsWith("/casework/intake?offset=")) {
        return routed
          ? []
          : [
              {
                id: CASE_ID,
                reference: "SAM-UNROUTED-01",
                version: 1,
                submitted: "2026-12-31T08:00:00Z",
                requested_department: "Water Supply",
                delegated: false,
                designated_reviewer: null,
                review_state: "Awaiting initial routing",
              },
            ];
      }
      if (path === "/casework/intake-reviewers") {
        return [{ officer: STAFF_ID, department: DEP_ID, label: "Water Supply · Duty Officer" }];
      }
      if (path === `/casework/intake/${CASE_ID}`) {
        return {
          id: CASE_ID,
          reference: "SAM-UNROUTED-01",
          status: "awaiting_human_review",
          version: 1,
          submitted: "2026-12-31T08:00:00Z",
          awaiting_initial_routing: true,
          priority: "HIGH",
          suggested_category: "Irregular water supply",
          suggested_department: "D002 · Water Supply",
          delegated: false,
          designated_reviewer: null,
          review_state: "Awaiting initial routing",
          protected: true,
          sealed: true,
          complaint_text: null,
          citizen_identity_sealed: true,
          locality: null,
          taluka: null,
          categories: [
            {
              id: CAT_ID,
              name: "D002 · Water Supply / Irregular water supply",
              department_id: DEP_ID,
              department_name: "D002 · Water Supply",
            },
          ],
        };
      }
      if (path === `/casework/intake/${CASE_ID}/decision` && opts?.method === "POST") {
        routed = true;
        return { status: "routed", version: 2, department_name: "D002 · Water Supply" };
      }
      return null;
    });

    renderIntake("/intake");

    const refLink = await screen.findByRole("link", { name: "SAM-UNROUTED-01" });
    expect(screen.getByRole("link", { name: "Open review" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Designate reviewer for SAM-UNROUTED-01/i })).toBeTruthy();

    fireEvent.click(refLink);

    await screen.findByRole("heading", { name: "Initial review details" });
    expect(screen.getAllByText(/Awaiting initial routing/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/Complaint text and citizen identity remain sealed/i)).toBeTruthy();
    expect(screen.getByRole("link", { name: /Back to Initial review/i })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Confirm designation" })).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Department & category"), { target: { value: CAT_ID } });
    fireEvent.change(screen.getByLabelText("Reason"), { target: { value: "Verified water supply" } });
    fireEvent.click(screen.getByRole("button", { name: "Route case" }));

    await waitFor(() =>
      expect(screen.getByText(/Routed SAM-UNROUTED-01 to D002 · Water Supply/i)).toBeTruthy(),
    );
    await waitFor(() =>
      expect(screen.getByText("No submissions awaiting routing.")).toBeTruthy(),
    );
  });
});
