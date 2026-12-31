import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Voice } from "../voice";

describe("isolated voice intake", () => {
  it("requires consent, editing and explicit use of a fictional transcript", async () => {
    const useText = vi.fn();
    const fetcher = vi.fn(async (_url: string, options: RequestInit) => {
      if (options.method === "POST") {
        expect(options.headers).toMatchObject({ "X-Audio-Consent": "explicit" });
        return Response.json({ transcript: "Fictional water issue", source: "fictional_transport" });
      }
      return Response.json({ fixture_only: true });
    });
    vi.stubGlobal("fetch", fetcher);
    render(<Voice language="en" draft={{id: crypto.randomUUID(), version: 1, human_review_required: false}} onUse={useText} />);
    const input = await screen.findByLabelText("Approved fictional WAV");
    fireEvent.change(input, { target: { files: [new File(["fixture"], "test.wav")] } });
    const button = screen.getByText("Consent and transcribe fixture");
    expect(button).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(button);
    const preview = await screen.findByDisplayValue("Fictional water issue");
    expect(useText).not.toHaveBeenCalled();
    fireEvent.change(preview, {target: {value: "Edited fictional issue"}});
    fireEvent.click(screen.getByText("Use edited text"));
    expect(useText).toHaveBeenCalledWith("Edited fictional issue");
    expect(fetcher).toHaveBeenCalledTimes(2);
  });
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
  it("pauses, resumes and discards a paused clip without publishing audio", async () => {
    const stop = vi.fn();
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    vi.stubGlobal("navigator", Object.create(window.navigator, {
      mediaDevices: { value: { getUserMedia: async () => ({ getTracks: () => [{ stop }] }) } },
    }));
    const pause = vi.fn(), resume = vi.fn();
    vi.stubGlobal("MediaRecorder", class {
      state = "inactive";
      start() { this.state = "recording"; }
      pause() { pause(); this.state = "paused"; }
      resume() { resume(); this.state = "recording"; }
      stop() { this.state = "inactive"; }
    });
    render(<Voice language="en" onUse={vi.fn()} />);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByText("Start recording"));
    await screen.findByText("Listening…");
    fireEvent.click(await screen.findByRole("button", { name: "Pause recording" }));
    expect(screen.getByText("Paused")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Resume recording" }));
    fireEvent.click(screen.getByRole("button", { name: "Pause recording" }));
    fireEvent.click(screen.getByRole("button", { name: "Discard" }));
    expect(pause).toHaveBeenCalledTimes(2);
    expect(resume).toHaveBeenCalledOnce();
    expect(stop).toHaveBeenCalledOnce();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(fetcher).not.toHaveBeenCalled();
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
  it("plays only fixed instructions on request and supports stop and mute", () => {
    const speak = vi.fn(), cancel = vi.fn();
    vi.stubGlobal("speechSynthesis", {
      getVoices: () => [{ localService: true, lang: "en-IN" }],
      speak, cancel, addEventListener: vi.fn(), removeEventListener: vi.fn(),
    });
    vi.stubGlobal("SpeechSynthesisUtterance", class {
      text: string;
      constructor(text: string) { this.text = text; }
    });
    render(<Voice language="en" onUse={vi.fn()} />);
    expect(speak).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Read instructions"));
    expect(speak.mock.calls[0][0].text).toMatch(/^Use the text field/);
    cancel.mockClear();
    fireEvent.click(screen.getByText("Stop playback"));
    expect(cancel).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByText("Mute"));
    expect(screen.getByText("Read instructions")).toBeDisabled();
  });
});
