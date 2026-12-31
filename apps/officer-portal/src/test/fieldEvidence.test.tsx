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
});
