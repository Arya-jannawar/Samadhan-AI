import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { Resolutions } from "../resolutions";
import { NewDraft } from "../intake";

function renderQ(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={qc}>{ui}</QueryClientProvider>
    </MemoryRouter>,
  );
}

const gid = "11111111-1111-4111-8111-111111111111";
const catId = "22222222-2222-4222-8222-222222222222";

describe("Service referral UI and manual invalid-intent intake", () => {
  it("hides referral form and send button when record is unavailable or unauthorized", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string | URL) => {
        const u = String(url);
        if (u.endsWith("/referral")) {
          return new Response("Not found", { status: 404 });
        }
        return Response.json({
          status: "awaiting_human_review",
          version: 1,
          history: [],
        });
      }),
    );

    renderQ(<Resolutions id={gid} />);
    await screen.findByText(/This record is unavailable for this account/i);
    expect(screen.queryByText(/Choose a service/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Send service referral/i })).not.toBeInTheDocument();
  });

  it("shows empty state without send button when service list is empty", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string | URL) => {
        const u = String(url);
        if (u.endsWith("/referral")) {
          return Response.json({ selected: null, options: [] });
        }
        return Response.json({
          status: "awaiting_human_review",
          version: 1,
          history: [],
        });
      }),
    );

    renderQ(<Resolutions id={gid} />);
    await screen.findByText(/No eligible services are currently available/i);
    expect(screen.queryByRole("button", { name: /Send service referral/i })).not.toBeInTheDocument();
  });

  it("shows loading state, loads real options, and requires service + consent before sending", async () => {
    let postedBody: unknown = null;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string | URL, init?: RequestInit) => {
        const u = String(url);
        if (u.endsWith("/referral") && init?.method === "POST") {
          postedBody = JSON.parse(String(init.body));
          return Response.json({ recorded: true });
        }
        if (u.endsWith("/referral")) {
          return Response.json({
            selected: null,
            options: [{ id: catId, label: "Water Supply Leak" }],
          });
        }
        return Response.json({
          status: "awaiting_human_review",
          version: 2,
          history: [],
        });
      }),
    );

    renderQ(<Resolutions id={gid} />);
    // Loading state appears before query resolves
    expect(screen.getByText(/Loading/i)).toBeInTheDocument();

    const select = await screen.findByRole("combobox");
    const sendBtn = screen.getByRole("button", { name: /Send service referral/i });
    expect(sendBtn).toBeDisabled();

    fireEvent.change(select, { target: { value: catId } });
    expect(sendBtn).toBeDisabled();

    fireEvent.click(screen.getByRole("checkbox"));
    expect(sendBtn).toBeEnabled();

    fireEvent.click(sendBtn);
    await waitFor(() => {
      expect(postedBody).toEqual({ version: 2, category: catId, consent: true });
    });
  });

  it("blocks 'who are u' in Manual Form via intent gate without calling POST /grievance-drafts", async () => {
    const fetchMock = vi.fn(async (url: string | URL) => {
      const u = String(url);
      if (u.includes("/omnichannel/capabilities")) {
        return Response.json({
          chatbot: { available: true, llm_configured: false },
          voice: { browser_supported: true, stt_configured: false, twilio_configured: false },
          whatsapp: { enabled: false, business_number: null, templates_approved: false },
          email: { enabled: false, mailbox: null },
          anonymous: { available: true },
          casework: { available: true },
        });
      }
      if (u.includes("/grievance-drafts") && !u.includes("?")) {
        throw new Error("Should not create draft for 'who are u'");
      }
      if (u.includes("/grievance-drafts?")) {
        return Response.json([]);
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
      return Response.json({});
    });
    vi.stubGlobal("fetch", fetchMock);

    renderQ(<NewDraft />);
    fireEvent.change(screen.getByLabelText(/Grievance description/i), { target: { value: "who are u" } });
    fireEvent.click(screen.getByRole("button", { name: /Save draft/i }));

    await screen.findByText(/I can only help with genuine civic and public-service grievances/i);
  });
});
