import { useState } from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { LocationConsentControl } from "../MultichannelHub";

function Harness() {
  const [locality, setLocality] = useState("");
  const [taluka, setTaluka] = useState("");
  return (
    <div>
      <label>
        Locality
        <input aria-label="Locality" value={locality} onChange={(e) => setLocality(e.target.value)} />
      </label>
      <label>
        Taluka
        <input aria-label="Taluka" value={taluka} onChange={(e) => setTaluka(e.target.value)} />
      </label>
      <LocationConsentControl
        onSuggestions={(s) => {
          if (s.locality) setLocality((prev) => (prev.trim() ? prev : s.locality ?? ""));
          const tVal = s.taluka ?? s.district;
          if (tVal) setTaluka((prev) => (prev.trim() ? prev : tVal));
        }}
      />
    </div>
  );
}

function renderHarness() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <Harness />
    </QueryClientProvider>,
  );
}

describe("LocationConsentControl", () => {
  it("discloses Nominatim, does not request geolocation on mount, and falls back when denied", async () => {
    const getCurrentPosition = vi.fn((_ok, err) => err({ code: 1 }));
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition },
      configurable: true,
    });

    renderHarness();
    expect(screen.getByText(/OpenStreetMap Nominatim/i)).toBeInTheDocument();
    expect(getCurrentPosition).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: /Use my current location/i }));
    expect(getCurrentPosition).toHaveBeenCalledTimes(1);
    expect(
      await screen.findByText(/Location permission denied\. You can enter locality and taluka manually\./i),
    ).toBeInTheDocument();
  });

  it("populates empty editable fields from suggestions without coordinates and preserves citizen edits", async () => {
    const getCurrentPosition = vi.fn((ok) =>
      ok({ coords: { latitude: 19.123456, longitude: 77.654321, accuracy: 25 } }),
    );
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition },
      configurable: true,
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({
          accepted: true,
          broad_latitude: 19.12,
          broad_longitude: 77.65,
          precision: "broad_1km",
          inaccurate: false,
          suggested_locality: "Vazirabad",
          suggested_taluka: "Nanded Taluka",
          suggested_district: "Nanded",
          geocode_status: "ok",
          attribution: "© OpenStreetMap contributors",
          note: "Approximate user-provided location; not verified proof.",
        }),
      ),
    );

    const { container } = renderHarness();
    // Citizen already entered a custom locality — must NOT be overwritten
    fireEvent.change(screen.getByLabelText("Locality"), { target: { value: "My Custom Ward" } });
    fireEvent.click(screen.getByRole("button", { name: /Use my current location/i }));

    expect(
      await screen.findByText("Approximate location attached (about 1 km precision)."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Locality")).toHaveValue("My Custom Ward");
    expect(screen.getByLabelText("Taluka")).toHaveValue("Nanded Taluka");
    expect(container.textContent).not.toContain("19.12");
    expect(container.textContent).not.toContain("77.65");
  });

  it("explains when area names could not be identified and preserves manual entry", async () => {
    const getCurrentPosition = vi.fn((ok) =>
      ok({ coords: { latitude: 19.123456, longitude: 77.654321, accuracy: 25 } }),
    );
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition },
      configurable: true,
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({
          accepted: true,
          broad_latitude: 19.12,
          broad_longitude: 77.65,
          precision: "broad_1km",
          inaccurate: false,
          suggested_locality: null,
          suggested_taluka: null,
          suggested_district: null,
          geocode_status: "no_result",
          attribution: "© OpenStreetMap contributors",
          note: "Approximate user-provided location; not verified proof.",
        }),
      ),
    );

    const { container } = renderHarness();
    fireEvent.click(screen.getByRole("button", { name: /Use my current location/i }));

    expect(
      await screen.findByText(/Area names could not be identified automatically/i),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Locality")).toHaveValue("");
    expect(container.textContent).not.toContain("19.12");
    expect(container.textContent).not.toContain("77.65");
  });
});
