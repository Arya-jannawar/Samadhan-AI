import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AnonymousIntakePanel, ChatbotIntake, VoiceAssistantPanel } from "../MultichannelHub";
import { NewDraft } from "../intake";

function renderQ(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={qc}>{ui}</QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("Voice, Anonymous location, and Channel tabs", () => {
  it("supports Voice manual locality/taluka entry without GPS and preserves edits on GPS suggestions", async () => {
    const onUse = vi.fn();
    const getCurrentPosition = vi.fn((ok) =>
      ok({ coords: { latitude: 19.1538, longitude: 77.3197, accuracy: 20 } }),
    );
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition },
      configurable: true,
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string | URL) => {
        if (String(url).includes("/omnichannel/intent-gate")) {
          return Response.json({
            intent_class: "VALID_GRIEVANCE",
            confidence: 0.9,
            language: "en",
            reply_style: "en",
            allow_draft_creation: true,
            reply: "",
            source: "deterministic",
          });
        }
        return Response.json({
          accepted: true,
          broad_latitude: 19.15,
          broad_longitude: 77.32,
          precision: "broad_1km",
          inaccurate: false,
          suggested_locality: "Waghala",
          suggested_taluka: "Nanded",
          suggested_district: "Nanded",
          geocode_status: "success",
          attribution: "© OpenStreetMap contributors",
          note: "Approximate user-provided location; not verified proof.",
        });
      }),
    );

    const { container } = renderQ(
      <VoiceAssistantPanel sttConfigured={false} twilioConfigured={false} onUseTranscript={onUse} />,
    );

    // Manual entry without GPS
    fireEvent.change(screen.getByLabelText(/Locality/i), { target: { value: "My Ward 7" } });
    fireEvent.change(screen.getByLabelText(/Editable transcript/i), { target: { value: "Water leak near school" } });

    // Trigger GPS: keeps edited Locality ("My Ward 7"), fills blank Taluka ("Nanded"), hides coords
    fireEvent.click(screen.getByRole("button", { name: /Use my current location/i }));
    expect(await screen.findByText("Approximate location attached (about 1 km precision).")).toBeInTheDocument();
    expect(screen.getByLabelText(/Locality/i)).toHaveValue("My Ward 7");
    expect(screen.getByLabelText(/Taluka/i)).toHaveValue("Nanded");
    expect(container.textContent).not.toContain("19.15");
    expect(container.textContent).not.toContain("77.32");

    fireEvent.click(screen.getByRole("button", { name: /Create reviewable draft from transcript/i }));
    await waitFor(() => {
      expect(onUse).toHaveBeenCalledWith("Water leak near school", "en", "My Ward 7", "Nanded");
    });
  });

  it("supports Anonymous manual submission and GPS denial fallback without coordinates", async () => {
    const getCurrentPosition = vi.fn((_ok, err) => err({ code: 1 }));
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition },
      configurable: true,
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({
          reference: "SAM-ANON-1234",
          tracking_token: "tok-secret-999",
          status: "awaiting_human_review",
          privacy_mode: "anonymous",
          notice: "Save this tracking token securely.",
        }),
      ),
    );

    const { container } = renderQ(<AnonymousIntakePanel />);
    fireEvent.click(screen.getByRole("button", { name: /Use my current location/i }));
    expect(
      await screen.findByText(/Location permission denied\. You can enter locality and taluka manually\./i),
    ).toBeInTheDocument();

    fireEvent.change(container.querySelector("textarea")!, {
      target: { value: "Streetlight broken near market" },
    });
    fireEvent.change(screen.getByLabelText(/^Locality$/i), { target: { value: "Market Square" } });
    fireEvent.change(screen.getByLabelText(/^Taluka$/i), { target: { value: "Nanded" } });
    fireEvent.click(screen.getByRole("button", { name: /Submit anonymously/i }));

    await waitFor(() => expect(screen.getByText("SAM-ANON-1234")).toBeInTheDocument());
  });

  it("omits the Email tab from the citizen channel selector on Report an Issue", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({
          chatbot: { available: true, llm_configured: false },
          voice: { browser_supported: true, stt_configured: false, twilio_configured: false },
          whatsapp: { enabled: true, business_number: "15556336244", templates_approved: false },
          email: { enabled: false, mailbox: null },
          anonymous: { available: true },
          casework: { available: true },
        }),
      ),
    );

    renderQ(<NewDraft />);
    expect(screen.getByRole("tab", { name: /Manual form/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /AI Chatbot/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Voice assistant/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /WhatsApp/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Anonymous/i })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /Email/i })).not.toBeInTheDocument();
  });

  it("renders Locality -> Taluka -> Use my current location order in Voice, Anonymous, and Chatbot", () => {
    for (const ui of [
      <VoiceAssistantPanel key="v" sttConfigured={false} twilioConfigured={false} onUseTranscript={vi.fn()} />,
      <AnonymousIntakePanel key="a" />,
      <ChatbotIntake key="c" />,
    ]) {
      const { unmount } = renderQ(ui);
      const loc = screen.getByLabelText(/Locality/i);
      const tal = screen.getByLabelText(/Taluka/i);
      const gps = screen.getByRole("button", { name: /Use my current location/i });
      expect(loc.compareDocumentPosition(tal) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
      expect(tal.compareDocumentPosition(gps) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
      unmount();
    }
  });

  it("populates editable transcript on stop without concatenating duplicate Web Speech/server results", async () => {
    const onUse = vi.fn();
    const stopTrack = vi.fn();
    vi.stubGlobal(
      "navigator",
      Object.create(window.navigator, {
        mediaDevices: { value: { getUserMedia: async () => ({ getTracks: () => [{ stop: stopTrack }] }) } },
      }),
    );
    vi.stubGlobal(
      "MediaRecorder",
      class {
        mimeType = "audio/webm";
        ondataavailable: ((ev: { data: Blob }) => void) | null = null;
        onstop: (() => void) | null = null;
        start() {}
        stop() {
          this.ondataavailable?.({ data: new Blob(["audio"], { type: "audio/webm" }) });
          this.onstop?.();
        }
      },
    );
    vi.stubGlobal(
      "SpeechRecognition",
      class {
        lang = "en-IN";
        interimResults = true;
        continuous = true;
        onresult: ((e: unknown) => void) | null = null;
        start() {
          // Interim result should be ignored, duplicate final result should not repeat
          this.onresult?.({
            resultIndex: 0,
            results: [{ 0: { transcript: "Water leak" }, isFinal: false }],
          });
          this.onresult?.({
            resultIndex: 0,
            results: [{ 0: { transcript: "Water leak" }, isFinal: true }],
          });
          this.onresult?.({
            resultIndex: 0,
            results: [{ 0: { transcript: "Water leak" }, isFinal: true }],
          });
        }
        stop() {}
      },
    );
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string | URL) => {
        if (String(url).includes("/omnichannel/intent-gate")) {
          return Response.json({
            intent_class: "VALID_GRIEVANCE",
            confidence: 0.9,
            language: "en",
            reply_style: "en",
            allow_draft_creation: true,
            reply: "",
            source: "deterministic",
          });
        }
        return Response.json({ transcript: "Water leak near Ward 5", provider: "groq", fallback_to_text: false });
      }),
    );
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: () => "blob:mock-audio",
      revokeObjectURL: () => {},
    });

    renderQ(<VoiceAssistantPanel sttConfigured={true} twilioConfigured={false} onUseTranscript={onUse} />);

    // Empty transcript cannot create a draft
    const createBtn = screen.getByRole("button", { name: /Create reviewable draft from transcript/i });
    expect(createBtn).toBeDisabled();

    fireEvent.click(screen.getByLabelText(/I consent to device microphone recording/i));
    fireEvent.click(screen.getByRole("button", { name: /Start recording/i }));

    // Web Speech final result appears once (no duplicate interim words)
    const textarea = (await screen.findByLabelText(/Editable transcript/i)) as HTMLTextAreaElement;
    expect(textarea.value).toBe("Water leak");

    // Stop recording -> server transcript takes precedence without concatenating "Water leak Water leak near Ward 5"
    fireEvent.click(screen.getByRole("button", { name: /Stop/i }));
    await waitFor(() => {
      expect(textarea.value).toBe("Water leak near Ward 5");
    });

    expect(createBtn).toBeEnabled();
    fireEvent.click(createBtn);
    await waitFor(() => {
      expect(onUse).toHaveBeenCalledWith("Water leak near Ward 5", "en", null, null);
    });
  });

  it("shows fallback message and keeps manual typing available when transcription fails", async () => {
    vi.stubGlobal(
      "navigator",
      Object.create(window.navigator, {
        mediaDevices: { value: { getUserMedia: async () => ({ getTracks: () => [{ stop: vi.fn() }] }) } },
      }),
    );
    vi.stubGlobal(
      "MediaRecorder",
      class {
        mimeType = "audio/webm";
        ondataavailable: ((ev: { data: Blob }) => void) | null = null;
        onstop: (() => void) | null = null;
        start() {}
        stop() {
          this.ondataavailable?.({ data: new Blob(["audio"], { type: "audio/webm" }) });
          this.onstop?.();
        }
      },
    );
    vi.stubGlobal("SpeechRecognition", undefined);
    vi.stubGlobal("webkitSpeechRecognition", undefined);
    vi.stubGlobal("fetch", vi.fn(async () => new Response("Unauthorized", { status: 401 })));
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: () => "blob:mock-audio",
      revokeObjectURL: () => {},
    });

    renderQ(<VoiceAssistantPanel sttConfigured={true} twilioConfigured={false} onUseTranscript={vi.fn()} />);
    fireEvent.click(screen.getByLabelText(/I consent to device microphone recording/i));
    fireEvent.click(screen.getByRole("button", { name: /Start recording/i }));
    fireEvent.click(await screen.findByRole("button", { name: /Stop/i }));

    await screen.findByText(/Transcription unavailable or no speech detected/i);
    expect(screen.getByRole("button", { name: /Create reviewable draft from transcript/i })).toBeDisabled();
  });

  it("blocks non-grievance input in ChatbotIntake and VoiceAssistantPanel without creating drafts", async () => {
    const fetchMock = vi.fn(async (url: string | URL) => {
      const u = String(url);
      if (u.includes("/omnichannel/chat-intake")) {
        return Response.json({
          intent_class: "UNRELATED",
          confidence: 0.92,
          language: "en",
          reply: "I can only help with genuine civic and public-service grievances.",
          draft: null,
          preview: null,
          missing_information: [],
          ollama_used: false,
          rag_used: false,
        });
      }
      if (u.includes("/omnichannel/intent-gate")) {
        return Response.json({
          intent_class: "UNRELATED",
          confidence: 0.92,
          language: "en",
          reply_style: "en",
          allow_draft_creation: false,
          reply: "I can only help with genuine civic and public-service grievances.",
          source: "deterministic",
        });
      }
      throw new Error(`Unexpected draft/grievance call: ${u}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    const { unmount } = renderQ(<ChatbotIntake />);
    fireEvent.change(screen.getByPlaceholderText(/Type your message/i), { target: { value: "Tell me a joke" } });
    fireEvent.click(screen.getByRole("button", { name: /Send/i }));
    await screen.findByText(/I can only help with genuine civic and public-service grievances/i);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    unmount();

    const onUse = vi.fn();
    renderQ(<VoiceAssistantPanel sttConfigured={false} twilioConfigured={false} onUseTranscript={onUse} />);
    fireEvent.change(screen.getByLabelText(/Editable transcript/i), { target: { value: "Tell me a joke" } });
    fireEvent.click(screen.getByRole("button", { name: /Create reviewable draft from transcript/i }));
    await screen.findByText(/I can only help with genuine civic and public-service grievances/i);
    expect(onUse).not.toHaveBeenCalled();
  });
});
