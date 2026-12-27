import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Voice } from "../voice";

describe("isolated voice intake", () => {
  it.each([
    ["en", "Start recording"],
    ["hi", "रिकॉर्डिंग शुरू करें"],
    ["mr", "ध्वनिमुद्रण सुरू करा"],
  ] as const)("requires consent in %s", (language, label) => {
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    render(<Voice language={language} onUse={vi.fn()} />);
    expect(screen.getByRole("button", { name: label })).toBeDisabled();
    expect(fetcher).not.toHaveBeenCalled();
  });
  it("keeps text available after permission denial", async () => {
    const getUserMedia = vi.fn().mockRejectedValue(Error("denied"));
    vi.stubGlobal("MediaRecorder", class {});
    vi.stubGlobal(
      "navigator",
      Object.create(window.navigator, {
        mediaDevices: { value: { getUserMedia } },
      }),
    );
    render(<Voice language="en" onUse={vi.fn()} />);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByText("Start recording"));
    await screen.findByText(
      "Microphone unavailable. You can continue by typing.",
    );
    expect(getUserMedia).toHaveBeenCalledTimes(1);
  });
  it("releases a late microphone permission after cancellation", async () => {
    const stop = vi.fn();
    let grant!: (value: unknown) => void;
    vi.stubGlobal("MediaRecorder", class {});
    vi.stubGlobal(
      "navigator",
      Object.create(window.navigator, {
        mediaDevices: {
          value: {
            getUserMedia: () =>
              new Promise((r) => {
                grant = r;
              }),
          },
        },
      }),
    );
    render(<Voice language="en" onUse={vi.fn()} />);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByText("Start recording"));
    fireEvent.click(screen.getByText("Discard"));
    grant({ getTracks: () => [{ stop }] });
    await waitFor(() => expect(stop).toHaveBeenCalledOnce());
  });
  it("rejects cloud-only voices", () => {
    const speak = vi.fn();
    vi.stubGlobal("speechSynthesis", {
      getVoices: () => [{ localService: false, lang: "en-IN" }],
      speak,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      cancel: vi.fn(),
    });
    render(<Voice language="en" onUse={vi.fn()} />);
    expect(screen.getByText("Read instructions")).toBeDisabled();
    expect(speak).not.toHaveBeenCalled();
  });
});
