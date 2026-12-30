import { describe, it, expect, vi, beforeEach } from "vitest";
import {
  render,
  screen,
  fireEvent,
  waitFor,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import App from "../App";
import { LocaleProvider } from "../i18n";
import { cache, session, api, ApiError } from "../api";
import { profile } from "../contracts";
const id = "b5dd7f19-250f-41da-8658-d74693ac7266",
  qid = "6424b749-b424-4785-badd-ccd530c31bb0",
  at = "2026-01-03T12:00:00Z";
const me = {
  id,
  email: "fixture@example.com",
  display_name: "Fictional Citizen",
};
const d = {
  id,
  language: "en",
  complaint_text: "<img src=x onerror=alert(1)>",
  summary: null,
  locality: null,
  taluka: null,
  state: "captured",
  human_review_required: true,
  version: 1,
  updated_at: at,
};
const g = {
  id,
  reference: "SAM-FICTIONAL",
  status: "awaiting_human_review",
  created_at: at,
  complaint_text: d.complaint_text,
  human_review_required: true,
};
const p = {
  draft: d,
  classification: {
    state: "unclassified",
    candidate_category_id: null,
    recommended_department_id: null,
    source: "local_exact_name",
  },
  clarification_answers: [],
  preview_token: "fictional-preview",
};
const url = "/grievance-drafts/" + id;
type Route = (path: string, init: RequestInit) => unknown | Promise<unknown>;
function backend(route?: Route, expires = 600) {
  return vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init: RequestInit) => {
      const u = path.replace(/^\/api\/v1/, "");
      const result = await route?.(u, init);
      if (result instanceof Response) return result;
      const data =
        result ??
        (u === "/auth/login"
          ? {
              access_token: "fixture-token",
              token_type: "bearer",
              expires_in: expires,
            }
          : u === "/auth/me"
            ? me
            : u === url
              ? d
              : u === url + "/preview"
                ? p
                : u.endsWith("/clarifications")
                  ? []
                  : u.split("?")[0] === "/grievances/" + id
                    ? g
                    : []);
      return new Response(JSON.stringify(data), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
}
function page(path: string) {
  return render(
    <QueryClientProvider client={cache}>
      <LocaleProvider>
        <MemoryRouter initialEntries={[path]}>
          <App />
        </MemoryRouter>
      </LocaleProvider>
    </QueryClientProvider>,
  );
}
async function login() {
  await session.login(me.email, "fictional password");
}
function press(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
}
function fill(name: string, value: string) {
  fireEvent.change(screen.getByLabelText(name, { exact: true }), {
    target: { value },
  });
}
describe("citizen portal, fictional transport only", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_CASEWORK_ENABLED", "");
    vi.stubEnv("VITE_PHASE10_LAB", "");
    vi.stubEnv("VITE_PHASE11_LAB", "");
    vi.stubEnv("VITE_WORKFLOW_ENABLED", "");
  });
  it("protects private routes without requesting private data", () => {
    const f = vi.fn();
    vi.stubGlobal("fetch", f);
    page("/dashboard");
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeVisible();
    expect(f).not.toHaveBeenCalled();
  });
  it("replays the illustrative handoff and opens FAQ answers without API calls", () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    page("/");
    press("Replay demo");
    expect(screen.queryByText("Grievance successfully registered")).toBeNull();
    press("Add location");
    press("Assign department");
    expect(screen.getByText("Grievance successfully registered")).toBeVisible();
    const question = "Is Samadhan AI an official government platform?";
    press(question);
    expect(screen.getByRole("button", { name: question })).toHaveAttribute("aria-expanded", "true");
    expect(fetch).not.toHaveBeenCalled();
  });
  it("keeps a suggested topic through sign-in without submitting a grievance", async () => {
    backend();
    page("/");
    fireEvent.click(screen.getByRole("link", { name: "Water Supply" }));
    fill("Email address", me.email);
    fill("Password", "fictional password");
    press("Sign in");
    expect(await screen.findByText(/Suggested topic · Water Supply/)).toBeVisible();
    expect(screen.getByLabelText("Grievance description")).toHaveValue("");
  });
  it("localizes navigation and exposes a skip link", () => {
    page("/");
    expect(
      screen.getByRole("link", { name: "Skip to content" }),
    ).toBeInTheDocument();
    fill("Language", "mr");
    expect(
      screen.getByRole("heading", { name: /तुमच्या समस्या/ }),
    ).toBeVisible();
    expect(document.documentElement.lang).toBe("mr");
    fill("भाषा", "hi");
    expect(document.documentElement.lang).toBe("hi");
  });
  it("retries the same sandbox message and opens the shared draft", async () => {
    vi.stubEnv("VITE_PHASE10_LAB", "true");
    const deliveries: Array<{ message_id: string; complaint_text: string }> = [];
    backend((path, init) => {
      if (path !== "/whatsapp-sandbox/messages") return;
      deliveries.push(JSON.parse(String(init.body)));
      return deliveries.length === 1
        ? new Response(null, { status: 503 })
        : { draft_id: id };
    });
    await login();
    page("/intake");
    fireEvent.click(screen.getByRole("link", { name: "WhatsApp sandbox" }));
    fill("Grievance description", "Fictional water issue");
    press("Save draft");
    await screen.findByRole("alert");
    press("Try again");
    expect(await screen.findByText(d.complaint_text, { selector: ".chat-message" })).toBeVisible();
    expect(deliveries).toHaveLength(2);
    expect(deliveries[0]).toEqual(deliveries[1]);
  });
  it("registers with validation and signs in using the real contract", async () => {
    let reg = 0;
    backend((u) => {
      if (u === "/auth/register") {
        reg++;
        return me;
      }
    });
    page("/register");
    press("Create account");
    expect(await screen.findByRole("alert")).toBeVisible();
    expect(reg).toBe(0);
    fill("Display name", "Fictional");
    fill("Email address", me.email);
    fill("Password", "fictional password");
    press("Create account");
    await screen.findByRole("heading", { name: "Sign in" });
    fill("Email address", me.email);
    fill("Password", "fictional password");
    fireEvent.submit(screen.getByLabelText("Password").closest("form")!);
    expect(
      await screen.findByRole("heading", { name: "Welcome, Fictional Citizen" }),
    ).toBeVisible();
    expect(reg).toBe(1);
    await waitFor(() =>
      expect(screen.getAllByText("No records on this page.")).toHaveLength(2),
    );
    press("Sign out");
    expect(
      await screen.findByRole("heading", { name: "Sign in" }),
    ).toBeVisible();
  });
  it("expires and clears the in-memory session", async () => {
    vi.useFakeTimers();
    try {
      backend(undefined, 1);
      await login();
      vi.advanceTimersByTime(1001);
      expect(session.get()).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });
  it("handles 401, redacts server error bodies and rejects unexpected success data", async () => {
    backend();
    await login();
    backend(() => new Response("sensitive server details", { status: 401 }));
    await expect(api("/auth/me", profile)).rejects.toMatchObject({
      status: 401,
    });
    expect(session.get()).toBeNull();
    backend(() => ({ unexpected: "private" }));
    await expect(api("/auth/me", profile)).rejects.toMatchObject({
      status: 502,
    });
  });
  it("handles a disconnected request", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new Error("private server error")),
    );
    await expect(api("/auth/me", profile)).rejects.toBeInstanceOf(ApiError);
  });
  it("validates text and saves a draft only after submission", async () => {
    let body;
    backend((u, o) => {
      if (u === "/grievance-drafts" && o.method === "POST") {
        body = JSON.parse(String(o.body));
        return d;
      }
    });
    await login();
    page("/intake");
    expect(screen.getByRole("button", { name: "Save draft" })).toBeDisabled();
    fill("Grievance description", "Fictional service issue");
    press("Save draft");
    await screen.findByText(d.complaint_text, { selector: ".chat-message" });
    expect(body).toMatchObject({
      complaint_text: "Fictional service issue",
      language: "en",
    });
    expect(document.querySelector("img[src=x]")).toBeNull();
  });
  it("answers a server question using its current draft version", async () => {
    let sent: unknown;
    backend((u, o) => {
      if (u === url + "/clarifications")
        return sent
          ? []
          : [
              {
                id: qid,
                question_type: "onset",
                question: "Fictional question?",
              },
            ];
      if (u.endsWith("/answer")) {
        sent = JSON.parse(String(o.body));
        return { ...d, version: 2 };
      }
    });
    await login();
    page("/draft/" + id);
    await screen.findByText("Fictional question?");
    fill("Your answer", "Yesterday");
    press("Send answer");
    expect(await screen.findByText("Yesterday")).toBeVisible();
    expect(sent).toEqual({
      expected_version: 1,
      unknown: false,
      answer: "Yesterday",
    });
  });
  it("requires preview and consent and sends only one confirmation", async () => {
    let sent = 0;
    let release!: () => void;
    const barrier = new Promise<void>((r) => (release = r));
    backend(async (u, o) => {
      if (u === url + "/confirm") {
        sent++;
        expect(JSON.parse(String(o.body))).toEqual({
          expected_version: 1,
          confirmed: true,
          preview_token: "fictional-preview",
        });
        await barrier;
        return g;
      }
    });
    await login();
    page("/draft/" + id);
    await screen.findByText(d.complaint_text, { selector: ".chat-message" });
    press("Review preview");
    const confirm = await screen.findByRole("button", {
      name: "Confirm registration",
    });
    expect(confirm).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    await waitFor(() => expect(sent).toBe(1));
    release();
    expect(
      await screen.findByRole("heading", { name: g.reference }),
    ).toBeVisible();
  });
  it("invalidates a stale preview after conflict", async () => {
    backend((u) =>
      u === url + "/confirm"
        ? new Response("private", { status: 409 })
        : undefined,
    );
    await login();
    page("/draft/" + id);
    await screen.findByText(d.complaint_text, { selector: ".chat-message" });
    press("Review preview");
    fireEvent.click(await screen.findByRole("checkbox"));
    press("Confirm registration");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "record or preview changed",
    );
    expect(screen.queryByRole("checkbox")).toBeNull();
  });
  it("shows only recorded status and disables unsupported feedback", async () => {
    backend((u) =>
      u.includes("/history?")
        ? [
            {
              new_status: "registered",
              reason_code: "registered",
              created_at: at,
            },
          ]
        : undefined,
    );
    await login();
    page("/track/" + id);
    const timeline = await screen.findByRole("list", { name: "Status history" });
    expect(await within(timeline).findByText("Registered")).toBeVisible();
    expect(
      screen.getByText(/dispute submission are currently unavailable/),
    ).toBeVisible();
  });
  it("keeps another citizen’s record hidden", async () => {
    backend((u) =>
      u.startsWith("/grievances/")
        ? new Response("private grievance", { status: 404 })
        : undefined,
    );
    await login();
    page("/track/" + id);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "unavailable for this account",
    );
    expect(screen.queryByText("private grievance")).toBeNull();
  });

  it("refreshes a stale guided ticket and handles lost server state", async () => {
    vi.stubEnv("VITE_WORKFLOW_ENABLED", "true");
    const flow = {
      run: qid,
      revision: 1,
      outcome: "waiting",
      gate: "classification_review",
      interrupt_id: id,
      resource_version: 1,
      registered_grievance: null,
      target: null,
    };
    let sent: unknown;
    backend((u, o) => {
      if (u === "/workflows") return flow;
      if (u.endsWith("/resume")) {
        sent = JSON.parse(String(o.body));
        return new Response(null, { status: 409 });
      }
      if (u === "/workflows/" + qid) return new Response(null, { status: 404 });
    });
    await login();
    page("/draft/" + id);
    fireEvent.click(
      await screen.findByRole("button", { name: "Start guided session" }),
    );
    fireEvent.click(await screen.findByRole("button", { name: "Check again" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "record or preview changed",
    );
    expect(sent).toEqual({
      revision: 1,
      interrupt_id: id,
      decision: "recheck",
    });
    press("Refresh");
    expect(
      await screen.findByText(/Guided session is unavailable or expired/),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Confirm registration" }),
    ).toBeNull();
  });
  it("requires reconciliation after an ambiguous registration result", async () => {
    backend((u) =>
      u === url + "/confirm" ? new Response(null, { status: 503 }) : undefined,
    );
    await login();
    page("/draft/" + id);
    fireEvent.click(
      await screen.findByRole("button", { name: "Review preview" }),
    );
    fireEvent.click(await screen.findByRole("checkbox"));
    press("Confirm registration");
    expect(
      await screen.findByRole("link", { name: "Return to drafts" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Confirm registration" }),
    ).toBeNull();
  });
  it("retries a reviewed offline draft after refresh and reconnect", async () => {
    const online = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    const requests: unknown[] = [];
    backend((u, init) => {
      if (u === url + "/confirm") {
        requests.push(JSON.parse(String(init.body)));
        return g;
      }
    });
    await login();
    const first = page("/draft/" + id);
    fireEvent.click(await screen.findByRole("button", { name: "Review preview" }));
    fireEvent.click(await screen.findByRole("checkbox"));
    press("Confirm registration");
    await screen.findByText(/Registration pending/);
    expect(requests).toEqual([]);
    expect(Object.values(sessionStorage).join()).not.toContain(d.complaint_text);
    first.unmount();

    page("/dashboard");
    await screen.findByText(/Registration pending/);
    online.mockReturnValue(true);
    fireEvent(window, new Event("online"));
    expect(await screen.findByRole("link", { name: g.reference })).toBeVisible();
    fireEvent(window, new Event("online"));
    expect(requests).toEqual([{
      expected_version: p.draft.version,
      preview_token: p.preview_token,
      confirmed: true,
    }]);
    expect(sessionStorage.length).toBe(0);
  });
});

describe("fictional Phase 9 citizen decisions", () => {
  it.each([409, 503])(
    "reconciles a failed resolution response (%i)",
    async (status) => {
      vi.stubEnv("VITE_CASEWORK_ENABLED", "true");
      let attempts = 0;
      backend((u, o) => {
        if (u.startsWith("/casework/mine/") && u.includes("/resolutions"))
          return {
            status: "resolved",
            version: 5,
            history: [
              {
                id: qid,
                action: "resolve",
                version: 5,
                note: "Fictional resolved repair",
                at,
              },
            ],
          };
        if (u.endsWith("/decisions")) {
          attempts++;
          expect(JSON.parse(String(o.body))).toEqual({
            action: "dispute",
            confirmed: true,
            version: 5,
            resolution: qid,
            note: "Fictional follow up",
          });
          return new Response("private diagnostic", { status });
        }
      });
      await login();
      page("/track/" + id);
      expect(
        await screen.findByText("Fictional resolved repair"),
      ).toBeVisible();
      fill("Your decision", "dispute");
      fill("Feedback or dispute reason", "Fictional follow up");
      const button = screen.getByRole("button", { name: "Submit decision" });
      expect(button).toBeDisabled();
      fireEvent.click(screen.getByRole("checkbox"));
      fireEvent.click(button);
      fireEvent.click(button);
      expect(await screen.findByRole("alert")).toBeVisible();
      expect(attempts).toBe(1);
      expect(screen.queryByText("private diagnostic")).toBeNull();
      expect(button).toBeDisabled();
    },
  );
});

it("pairs a WhatsApp number in Settings and lets the citizen revoke it", async () => {
  let linked = false;
  backend((path, init) => {
    if (path !== "/whatsapp/link") return;
    if (init.method === "POST") {
      expect(JSON.parse(String(init.body))).toEqual({ phone: "+919000000001", language: "en" });
      return { code: "fictional-code" };
    }
    if (init.method === "DELETE") linked = false;
    return { linked, business_number: "919000000002" };
  });
  await login();
  page("/citizen/settings");
  await screen.findByText("Get linking code");
  fill("WhatsApp number with country code", "+919000000001");
  press("Get linking code");
  await screen.findByText("LINK fictional-code");
  expect(screen.getByText("+919000000002")).toHaveAttribute("href", "https://wa.me/919000000002");
  linked = true;
  press("Check connection");
  await screen.findByText("Unlink WhatsApp");
  press("Unlink WhatsApp");
  await screen.findByText("Get linking code");
  expect(linked).toBe(false);
});
