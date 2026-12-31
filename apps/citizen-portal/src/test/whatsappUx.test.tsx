import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { WhatsAppIntakePanel } from "../MultichannelHub";

function renderWithQuery(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("Public WhatsApp channel UX", () => {
  it("shows public business number, Open WhatsApp chat, and real WhatsApp draft without pairing controls", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/omnichannel/capabilities")) {
          return Response.json({
            chatbot: { available: true, llm_configured: false },
            voice: { browser_supported: true, stt_configured: false, twilio_configured: false },
            whatsapp: { enabled: true, business_number: "15556336244", templates_approved: false },
            email: { enabled: false, mailbox: null },
            anonymous: { available: true },
            casework: { available: true },
          });
        }
        return Response.json({
          memory: {
            active_draft_id: "draft-wa-1",
            last_channel: "whatsapp",
            pending_confirmation: true,
            last_grievance_ref: null,
          },
          active_drafts: [{ id: "draft-wa-1", version: 1, state: "awaiting_citizen_confirmation", language: "en" }],
        });
      }),
    );

    renderWithQuery(<WhatsAppIntakePanel />);
    expect(await screen.findByText("+15556336244")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open WhatsApp chat/i })).toHaveAttribute(
      "href",
      "https://wa.me/15556336244",
    );
    expect(await screen.findByText(/WhatsApp-originated draft ready for review/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Review and confirm draft/i })).toHaveAttribute(
      "href",
      "/draft/draft-wa-1",
    );
    expect(screen.queryByLabelText(/WhatsApp number/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Get linking code/i })).not.toBeInTheDocument();
  });

  it("shows an honest unavailable state when public WhatsApp is not configured", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/omnichannel/capabilities")) {
          return Response.json({
            chatbot: { available: true, llm_configured: false },
            voice: { browser_supported: true, stt_configured: false, twilio_configured: false },
            whatsapp: { enabled: false, business_number: null, templates_approved: false },
            email: { enabled: false, mailbox: null },
            anonymous: { available: true },
            casework: { available: true },
          });
        }
        return Response.json({
          memory: { active_draft_id: null, last_channel: "web", pending_confirmation: false, last_grievance_ref: null },
          active_drafts: [],
        });
      }),
    );

    renderWithQuery(<WhatsAppIntakePanel />);
    expect(
      await screen.findByText(/WhatsApp intake is currently unavailable because no public business number is configured\./i),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Open WhatsApp chat/i })).not.toBeInTheDocument();
  });
});
