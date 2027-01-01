import { expect, it, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import App from "../App";
import { cache, session } from "../api";
const dep = "23d39c27-91c9-4d82-a022-ca65a2ae9219",
  gid = "8b00fee2-be12-4a3c-868e-d4f8f1549b38";
const row = {
  id: gid,
  reference: "FIXTURE-CASE",
  status: "awaiting_human_review",
  version: 1,
  category: null,
  department: null,
  created_at: null,
  review: true,
};
const text = "<img src=x onerror=alert(1)>";
function mock(custom?: (p: string, o: RequestInit) => unknown) {
  return vi.stubGlobal(
    "fetch",
    vi.fn(async (p: string, o: RequestInit) => {
      const data =
        custom?.(p, o) ??
        (p.includes("/supporting-files/") ? null : p.endsWith("/tasks") || p.endsWith("/field-reviews") || p.endsWith("/duplicates") || p.endsWith("/history") ? [] : p.endsWith("/evidence") ? { before: null, after: null, before_requested: false, reviews: [] } : p.endsWith("/recommendations") ? { status: "unavailable", suggestion: null, evidence_summary: null, supporting_ids: [], human_review_required: true, provenance: "deterministic_local", limitations: [] } : p.endsWith("/sla") ? { observed: { state: "on_track", deadline: null, elapsed_seconds: 10, remaining_seconds: 100 }, risk: { band: "low", score: 0.1, factors: {} }, history: null } : p.includes("/automation/departments/") ? {proposals:[],notifications:[],suggested:[],provider:"disabled"} : p.endsWith("/auth/login")
          ? { access_token: "fictional", expires_in: 600, token_type: "bearer" }
          : p.endsWith("/auth/me")
            ? {
                id: gid,
                display_name: "Fictional reviewer",
                email: "fictional@example.test",
              }
            : p.endsWith("/access")
              ? {
                  departments: [{ id: dep, name: "Test works", assign: true }],
                  admin: false,
                  audit: false,
                }
              : p.includes("/queue?")
                ? {
                    items: [row],
                    counts: {
                      mine: 0,
                      unassigned: 1,
                      pending_pairs: 0,
                      pending_escalations: 0,
                    },
                  }
                : p.includes("/options")
                  ? {
                      categories: [{ id: gid, name: "Fixture category" }],
                      officers: [],
                    }
                  : {
                      ...row,
                      policy: {
                        reason: "awaiting_classification",
                        human_review_required: true,
                        sensitive: false,
                        identity_hiding: false,
                        auto_resolution_allowed: false,
                        auto_close_forbidden: true,
                        advisory_withheld: true,
                      },
                      advisory: { state: "policy_withheld" },
                      statement: text,
                      locality: null,
                      taluka: null,
                      history: [],
                      assignee: null,
                      events: [],
                      pending_escalations: [],
                    });
      return data instanceof Response
        ? data
        : new Response(JSON.stringify(data), { status: 200 });
    }),
  );
}
function page(path = "/") {
  return render(
    <QueryClientProvider client={cache}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
async function login() {
  await session.login("fictional@example.test", "fictional test password");
}
it("protects private links and offers staff login without registration", () => {
  page("/admin");
  expect(screen.getByRole("heading", { name: "Staff sign in" })).toBeVisible();
  expect(screen.queryByRole("link", { name: /register/i })).toBeNull();
});
it("shows only the verified department and its current counts", async () => {
  mock();
  await login();
  page();
  expect(await screen.findByText("FIXTURE-CASE")).toBeVisible();
  expect(screen.queryByText("Administration")).toBeNull();
  fireEvent.change(screen.getByLabelText("Language"), {
    target: { value: "mr" },
  });
  expect(screen.getByRole("heading", { name: "प्रकरण सूची" })).toBeVisible();
});
it("renders grievance text literally and requires a current, confirmed review", async () => {
  let calls = 0;
  mock((p, o) => {
    if (p.endsWith("/decisions")) {
      calls++;
      expect(JSON.parse(String(o.body))).toEqual({
        action: "route",
        version: 1,
        confirmed: true,
        category: gid,
        note: "Fixture human review",
      });
      return new Response("hidden diagnostic", { status: 409 });
    }
  });
  await login();
  page("/cases/" + gid);
  expect(await screen.findByText(text)).toBeVisible();
  expect(document.querySelector("img[src=x]")).toBeNull();
  fireEvent.change(screen.getByLabelText("Decision"), {
    target: { value: "route" },
  });
  fireEvent.change(screen.getByLabelText("Reviewed category"), {
    target: { value: gid },
  });
  fireEvent.change(screen.getByLabelText("Decision reason"), {
    target: { value: "Fixture human review" },
  });
  expect(
    screen.getByRole("button", { name: "Record decision" }),
  ).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(screen.getByRole("button", { name: "Record decision" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("case changed");
  expect(calls).toBe(1);
  expect(screen.queryByText("hidden diagnostic")).toBeNull();
});
it("hides private data on 401 and clears the session", async () => {
  mock((p) =>
    p.includes("/queue?") ? new Response(null, { status: 401 }) : undefined,
  );
  await login();
  page();
  await waitFor(() =>
    expect(
      screen.getByRole("heading", { name: "Staff sign in" }),
    ).toBeVisible(),
  );
  expect(session.get()).toBeNull();
});

it("withholds identifiers when the evidence response contradicts its release status", async () => {
  mock((p) =>
    p.endsWith("/recommendations")
      ? {
          status: "unavailable",
          suggestion: null,
          evidence_summary: "validated_historical_records",
          supporting_ids: [dep],
          human_review_required: true,
          provenance: "deterministic_local",
          limitations: ["human_review_required"],
        }
      : undefined,
  );
  await login();
  page("/cases/" + gid);
  fireEvent.click(
    await screen.findByRole("button", { name: "Historical evidence" }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Request advisory" }));
  expect(await screen.findByRole("alert")).toBeVisible();
  expect(screen.queryByText("Historical reference " + dep)).toBeNull();
});
it("projects authorized admin fields and excludes extra sensitive backend fields", async () => {
  mock((p) =>
    p.endsWith("/access")
      ? { departments: [], admin: true, audit: false }
      : p.includes("/admin/users")
        ? [{ id: dep, is_active: true, password_hash: "private fixture value" }]
        : p.includes("/admin/departments")
          ? []
          : undefined,
  );
  await login();
  page("/admin");
  fireEvent.change(await screen.findByLabelText("Directory"), {
    target: { value: "users" },
  });
  expect(await screen.findByText(dep)).toBeVisible();
  expect(screen.queryByText("password_hash")).toBeNull();
  expect(screen.queryByText("private fixture value")).toBeNull();
  expect(screen.queryByRole("link", { name: "Audit review" })).toBeNull();
});

it("sends the selected pair version only after explicit reviewer confirmation", async () => {
  let submitted: unknown;
  mock((p, o) => {
    if (p.endsWith("/duplicate-candidates"))
      return {
        status: "candidates",
        candidates: [
          {
            pair_id: dep,
            other_grievance_id: dep,
            version: 3,
            similarity: {
              score: 0.91,
              semantic: 0.85,
              category: 1,
              locality: null,
              taluka: null,
              temporal: 1,
              reasons: ["same_category"],
            },
          },
        ],
      };
    if (p.endsWith("/review")) {
      submitted = JSON.parse(String(o.body));
      return {
        pair_id: dep,
        version: 4,
        state: "accepted",
        members: [gid, dep],
      };
    }
  });
  await login();
  page("/cases/" + gid);
  fireEvent.click(
    await screen.findByRole("button", { name: "Duplicate review" }),
  );
  const accept = await screen.findByRole("button", { name: "accept pair" });
  expect(accept).toBeDisabled();
  fireEvent.click(screen.getByLabelText("Confirm the next review action"));
  fireEvent.click(accept);
  await waitFor(() =>
    expect(submitted).toEqual({
      decision: "accept",
      reason: "same_incident",
      version: 3,
    }),
  );
  expect(await screen.findByText(/accepted · Version 4/)).toBeVisible();
});
it("rejects escalation context mismatches and sends a versioned supervisor decision", async () => {
  let wrong = true,
    verdict: unknown;
  mock((p, o) => {
    if (p.endsWith("/sla"))
      return {
        observed: {
          state: "breached",
          deadline: null,
          elapsed_seconds: 120,
          remaining_seconds: 0,
        },
        risk: { band: "high", score: 0.8, factors: {} },
        history: null,
      };
    if (p.endsWith("/sla/escalations/" + dep))
      return {
        id: dep,
        grievance_id: wrong ? dep : gid,
        version: 2,
        state: "pending",
        reason: "actual_breach",
      };
    if (p.endsWith("/review")) {
      verdict = JSON.parse(String(o.body));
      return { action: "mock_supervisor_review", delivery: "not_dispatched" };
    }
  });
  await login();
  page("/cases/" + gid);
  fireEvent.click(
    await screen.findByRole("button", { name: "SLA and escalation" }),
  );
  fireEvent.change(screen.getByLabelText("Existing proposal ID"), {
    target: { value: dep },
  });
  fireEvent.click(screen.getByRole("button", { name: "Inspect proposal" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Unavailable for this account",
  );
  expect(
    screen.queryByRole("button", { name: "accept escalation" }),
  ).toBeNull();
  wrong = false;
  fireEvent.click(screen.getByRole("button", { name: "Inspect proposal" }));
  const accept = await screen.findByRole("button", {
    name: "accept escalation",
  });
  expect(accept).toBeDisabled();
  fireEvent.click(screen.getByLabelText("Confirm supervisor decision"));
  fireEvent.click(accept);
  expect(await screen.findByText(/No notification dispatched/)).toBeVisible();
  expect(verdict).toEqual({
    version: 2,
    decision: "accept",
    reason: "supervisor_review_needed",
  });
});


it("marks work orders as simulated and requires a second human decision", async () => {
  vi.stubEnv("VITE_PHASE10_LAB","true");
  let state = "";
  const item=()=>({id:dep,kind:"work_order",state,version:4,simulated:true,target_id:null});
  mock((p,o)=>{
    if(p.includes("/automation/")){
      if(o.method==="POST" && p.endsWith("/proposals")){
        expect(JSON.parse(String(o.body))).toMatchObject({kind:"work_order",version:4});
        state="awaiting_approval";return item();
      }
      if(o.method==="POST" && p.endsWith("/proposals/"+dep)){
        expect(JSON.parse(String(o.body))).toEqual({decision:"approve",expected_version:4,resolution_note:null});
        state="succeeded";return item();
      }
      return {proposals:state?[item()]:[],suggested:["work_order"],notifications:[],provider:"disabled"};
    }
    if(p.includes("/cases/"))return {...row,status:"in_progress",version:4,department:dep,assignee:gid,statement:null,locality:null,taluka:null,history:[],events:[]};
  });
  await login();page("/cases/"+gid);
  fireEvent.click(await screen.findByRole("button",{name:"Propose simulated work order"}));
  const approve=await screen.findByRole("button",{name:"Approve proposal"});
  expect(state).toBe("awaiting_approval");fireEvent.click(approve);
  await waitFor(()=>expect(state).toBe("succeeded"));
  await waitFor(()=>expect(screen.queryByRole("button",{name:"Approve proposal"})).toBeNull());
  expect(screen.getByText("Simulated work order")).toBeVisible();
});

it("looks up the original request after a lost write response without resubmitting", async () => {
  vi.stubEnv("VITE_PHASE10_LAB", "true");
  let requestId = "", writes = 0;
  mock((path, options) => {
    if (path.includes("/automation/")) {
      if (options.method === "POST") {
        writes++;
        requestId = JSON.parse(String(options.body)).request_id;
        return new Response(null, { status: 503 });
      }
      if (requestId && path.endsWith("/requests/" + requestId))
        return { id: dep, kind: "work_order", state: "awaiting_approval", version: 4,
          simulated: true, target_id: null, request_id: requestId };
      return { proposals: [], notifications: [], suggested: ["work_order"], provider: "disabled" };
    }
    if (path.includes("/cases/")) return { ...row, status: "in_progress", version: 4,
      department: dep, assignee: gid, statement: null, locality: null, taluka: null, history: [], events: [] };
  });
  await login();
  page("/cases/" + gid);
  const button = await screen.findByRole("button", { name: "Propose simulated work order" });
  fireEvent.click(button);
  expect(await screen.findByText(/Recorded proposal state/i)).toBeVisible();
  expect(button).toBeDisabled();
  expect(writes).toBe(1);
});

it("filters and refreshes the scoped timeline, suppressing invalid payloads", async () => {
  vi.stubEnv("VITE_PHASE11_LAB", "true");
  let broken = false;
  mock(path => {
    if (path.endsWith("/access")) return {
      departments: [{id: dep, name: "Fixture", assign: true}], audit: true, admin: false
    };
    if (path.includes("/options")) return { categories: [], officers: [] };
    if (path.includes("/cases/") && !path.includes("/trace")) {
      return {
        ...row,
        policy: {
          reason: "awaiting_classification",
          human_review_required: true,
          sensitive: false,
          identity_hiding: false,
          auto_resolution_allowed: false,
          auto_close_forbidden: true,
          advisory_withheld: true,
        },
        advisory: { state: "policy_withheld" },
        statement: text,
        locality: null,
        taluka: null,
        history: [],
        assignee: null,
        events: [],
        pending_escalations: [],
      };
    }
    if (path.includes("/trace")) {
      if (!path.endsWith("?correlation="+dep)) return [];
      return [{run: gid, correlation: dep, node: "privacy", handoff: "human", reason: null,
        started: "2026-01-01T00:00:00Z", finished: "2026-01-01T00:00:00.125Z",
        execution: "local", outcome: "waiting", retry: 0, tool: "current_scope",
        error: broken ? "private diagnostic" : null}];
    }
    if (path.includes("/grievances/") && path.endsWith("/duplicate-candidates"))
      return { status: "insufficient_information", candidates: [] };
    if (path.includes("/grievances/") && path.endsWith("/sla"))
      return {
        observed: { state: "on_track", deadline: null, elapsed_seconds: 0, remaining_seconds: 3600 },
        risk: { band: "low", score: 0.1, factors: {} },
        history: null,
      };
  });
  await login();
  page("/cases/"+gid);
  expect(await screen.findByText("No recorded events")).toBeVisible();
  const input = screen.getByLabelText("Correlation ID");
  fireEvent.change(input, {target: {value:"invalid"}});
  expect(screen.getByRole("button",{name:"Filter"})).toBeDisabled();
  fireEvent.change(input, {target: {value:dep}});
  fireEvent.click(screen.getByRole("button",{name:"Filter"}));
  expect(await screen.findByText(/125 ms/)).toBeVisible();
  broken = true;
  fireEvent.click(screen.getByRole("button",{name:"Refresh timeline"}));
  expect(
    await screen.findByText("Timeline unavailable for this case."),
  ).toBeVisible();
  expect(screen.queryByText(/125 ms|private diagnostic/)).toBeNull();
  fireEvent.change(screen.getByLabelText("Language"),{target:{value:"mr"}});
  expect(screen.getByRole("button",{name:"घटनाक्रम पुन्हा पाहा"})).toBeVisible();
});

it.each([["true", false], ["false", true]])(
  "keeps trace private for lab flag %s and audit permission %s", async (flag, audit) => {
    vi.stubEnv("VITE_PHASE11_LAB", String(flag));
    let reads = 0;
    mock(path => {
      if (path.endsWith("/access")) return {
        departments: [{id: dep, name: "Fixture", assign: false}], audit, admin: false,
      };
      if (path.includes("/trace")) { reads++; return []; }
    });
    await login();
    page("/cases/" + gid);
    expect(await screen.findByText(text)).toBeVisible();
    expect(screen.queryByRole("heading", {name:"Local case timeline"})).toBeNull();
    expect(reads).toBe(0);
  }
);
