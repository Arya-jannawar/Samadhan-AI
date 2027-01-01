import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FieldVerification } from "../fieldVerification";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    api: vi.fn(),
  };
});

vi.mock("../photoComparison", () => ({
  describePhoto: vi.fn(async () => ({
    hash: "0".repeat(64),
    tiles: Array(64).fill(100),
    width: 100,
    height: 100,
    comparable: false,
  })),
  comparePhotos: vi.fn(() => ({
    similarity: "uncertain",
    changedTiles: 14,
    comparable: false,
  })),
}));

import { api } from "../api";

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("FieldVerification evidence workflow", () => {
  it("shows 'No before photo provided' and allows requesting one on existing cases", async () => {
    const mockApi = vi.mocked(api);
    mockApi.mockImplementation(async (path: string, _schema: unknown, opts?: { method?: string }) => {
      if (path.endsWith("/field-reviews")) return [];
      if (path.endsWith("/evidence")) {
        return { before: null, after: null, before_requested: false, reviews: [] };
      }
      if (path.endsWith("/request-before-photo") && opts?.method === "POST") {
        return { requested: true };
      }
      return null;
    });

    wrap(
      <FieldVerification
        statement="Water pipeline leakage"
        locality="Nanded"
        dep="00000000-0000-4000-8000-000000000001"
        gid="00000000-0000-4000-8000-000000000002"
        version={1}
      />,
    );

    await screen.findByText("No before photo provided");
    const reqBtn = screen.getByRole("button", { name: "Request before photo" });
    fireEvent.click(reqBtn);

    await waitFor(() =>
      expect(mockApi).toHaveBeenCalledWith(
        expect.stringContaining("/request-before-photo"),
        expect.anything(),
        expect.objectContaining({ method: "POST" }),
      ),
    );
  });

  it("allows officer after-photo upload when GPS is declined and marks metadata declined", async () => {
    const mockApi = vi.mocked(api);
    mockApi.mockImplementation(async (path: string, _schema: unknown, opts?: { method?: string }) => {
      if (path.endsWith("/field-reviews")) return [];
      if (path.endsWith("/evidence")) {
        return { before: null, after: null, before_requested: false, reviews: [] };
      }
      if (path.endsWith("/after-photo") && opts?.method === "POST") {
        return {
          id: "00000000-0000-4000-8000-000000000009",
          side: "after",
          uploaded_by_name: "Duty Officer",
          media_type: "image/png",
          sha256: "abcdef1234567890",
          captured_at: null,
          capture_source: "upload",
          location_status: "declined",
          coarse_locality: "Nanded",
          coarse_latitude: null,
          coarse_longitude: null,
          precise_latitude: null,
          precise_longitude: null,
          accuracy_m: null,
          created_at: "2026-12-31T08:00:00Z",
        };
      }
      return null;
    });

    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: {
        getCurrentPosition: (_ok: PositionCallback, err: PositionErrorCallback) =>
          err({ code: 1 } as GeolocationPositionError),
      },
    });

    wrap(
      <FieldVerification
        statement="Water pipeline leakage"
        locality="Nanded"
        dep="00000000-0000-4000-8000-000000000001"
        gid="00000000-0000-4000-8000-000000000002"
        version={1}
      />,
    );

    const file = new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], "repaired.png", {
      type: "image/png",
    });
    fireEvent.change(screen.getByLabelText("Upload after photo"), {
      target: { files: [file] },
    });

    await waitFor(() =>
      expect(mockApi).toHaveBeenCalledWith(
        expect.stringContaining("/after-photo"),
        expect.anything(),
        expect.objectContaining({
          method: "POST",
          body: expect.objectContaining({ location_status: "declined" }),
        }),
      ),
    );
  });

  it("compares attached evidence, saves officer observations for independent review, and renders saved review for second reviewer", async () => {
    const beforeId = "00000000-0000-4000-8000-000000000011";
    const afterId = "00000000-0000-4000-8000-000000000012";
    const reviewId = "00000000-0000-4000-8000-000000000013";
    let savedReview: Record<string, unknown> | null = null;
    const mockApi = vi.mocked(api);
    mockApi.mockImplementation(async (path: string, _schema: unknown, opts?: { method?: string; body?: unknown }) => {
      if (path.endsWith("/field-reviews") && opts?.method === "POST") {
        const body = (opts.body ?? {}) as { officer_notes?: unknown };
        savedReview = {
          id: reviewId,
          case_version: 1,
          created_at: "2026-12-31T09:00:00Z",
          approved: null,
          changed_regions: 14,
          exact_reuse: false,
          reported_match: "uncertain",
          requires_human_review: true,
          before: { locality: "Nanded", captured_at: null, media: "image/png", sha256: "aaaa" },
          after: { locality: "Nanded", captured_at: null, media: "image/png", sha256: "bbbb" },
          officer_notes: body.officer_notes ?? null,
        };
        return savedReview;
      }
      if (path.endsWith("/field-reviews")) {
        return savedReview ? [savedReview] : [];
      }
      if (path.endsWith("/evidence")) {
        return {
          before: {
            id: beforeId,
            side: "before",
            uploaded_by_name: "Citizen",
            media_type: "image/png",
            sha256: "aaaa11112222",
            captured_at: null,
            capture_source: "upload",
            location_status: "unavailable",
            coarse_locality: "Nanded",
            coarse_latitude: null,
            coarse_longitude: null,
            precise_latitude: null,
            precise_longitude: null,
            accuracy_m: null,
            created_at: "2026-12-31T08:00:00Z",
          },
          after: {
            id: afterId,
            side: "after",
            uploaded_by_name: "Duty Officer",
            media_type: "image/png",
            sha256: "bbbb11112222",
            captured_at: null,
            capture_source: "upload",
            location_status: "declined",
            coarse_locality: "Nanded",
            coarse_latitude: null,
            coarse_longitude: null,
            precise_latitude: null,
            precise_longitude: null,
            accuracy_m: null,
            created_at: "2026-12-31T08:30:00Z",
          },
          before_requested: false,
          reviews: [],
        };
      }
      if (path.endsWith("/download")) {
        return new Blob([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], { type: "image/png" });
      }
      return null;
    });

    wrap(
      <FieldVerification
        senior
        statement="Broken water main near school"
        locality="Nanded"
        dep="00000000-0000-4000-8000-000000000001"
        gid="00000000-0000-4000-8000-000000000002"
        version={1}
      />,
    );

    const compareBtn = await screen.findByRole("button", { name: "Compare citizen before & officer after" });
    fireEvent.click(compareBtn);

    await screen.findByText(/Broken water main near school/);
    expect(screen.getByText(/Request clearer photo evidence/)).toBeTruthy();
    expect(screen.getByText(/Request original capture time/)).toBeTruthy();
    expect(screen.getByText(/Request landmark or site location evidence/)).toBeTruthy();

    fireEvent.change(screen.getByLabelText("What appears to have changed"), {
      target: { value: "Pipe joint replaced" },
    });
    fireEvent.change(screen.getByLabelText("What remains uncertain"), {
      target: { value: "Timestamp missing" },
    });

    fireEvent.click(screen.getByRole("button", { name: "Save for independent review" }));

    await waitFor(() =>
      expect(mockApi).toHaveBeenCalledWith(
        expect.stringContaining("/field-reviews"),
        expect.anything(),
        expect.objectContaining({
          method: "POST",
          body: expect.objectContaining({
            before_evidence_id: beforeId,
            after_evidence_id: afterId,
            officer_notes: expect.objectContaining({
              changed: "Pipe joint replaced",
              uncertain: "Timestamp missing",
            }),
          }),
        }),
      ),
    );

    await screen.findByText("Saved for independent review");
    expect(screen.getByText(/What appears to have changed: Pipe joint replaced/)).toBeTruthy();
    expect(screen.getByText(/What remains uncertain: Timestamp missing/)).toBeTruthy();
  });
});
