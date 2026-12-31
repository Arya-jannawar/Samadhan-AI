import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { BeforePhotoControl } from "../BeforePhotoControl";
import { LocaleProvider } from "../i18n";

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <LocaleProvider>{ui}</LocaleProvider>
    </QueryClientProvider>,
  );
}

describe("BeforePhotoControl", () => {
  it("reuses consented grievance location without exposing precise coordinates", async () => {
    const onChange = vi.fn();
    wrap(
      <BeforePhotoControl
        consentedLocation={{
          latitude: 19.13827,
          longitude: 77.32104,
          accuracy_m: 15,
          coarse_locality: "Nanded Central",
        }}
        localityText="Nanded Central"
        onChange={onChange}
      />,
    );

    expect(
      screen.getByText(/already-consented grievance location will be reused/i),
    ).toBeTruthy();

    const file = new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], "leak.png", {
      type: "image/png",
    });
    const uploadInput = screen.getByLabelText("Upload before photo");
    fireEvent.change(uploadInput, { target: { files: [file] } });

    await waitFor(() => expect(onChange).toHaveBeenCalled());
    const payload = onChange.mock.calls[0][0];
    expect(payload.location_status).toBe("reused");
    expect(payload.latitude).toBe(19.13827);
    expect(screen.queryByText(/19\.13827/)).toBeNull();
    expect(screen.queryByText(/77\.32104/)).toBeNull();
    expect(screen.getByText(/Reused consented approximate location/i)).toBeTruthy();
  });

  it("allows photo upload when GPS permission is declined without claiming verification", async () => {
    const onChange = vi.fn();
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: {
        getCurrentPosition: (_ok: PositionCallback, err: PositionErrorCallback) =>
          err({ code: 1 } as GeolocationPositionError),
      },
    });

    wrap(<BeforePhotoControl onChange={onChange} />);

    const file = new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], "pothole.png", {
      type: "image/png",
    });
    const cameraInput = screen.getByLabelText("Take before photo");
    fireEvent.change(cameraInput, { target: { files: [file] } });

    await waitFor(() => expect(onChange).toHaveBeenCalled());
    const payload = onChange.mock.calls[0][0];
    expect(payload.location_status).toBe("declined");
    expect(payload.latitude).toBeNull();
    expect(screen.getByText(/Uploaded without location\/time verification/i)).toBeTruthy();
  });
});
