# HackFusion demo script (Team BedRock)

This walkthrough matches the [HackFusion problem statement](https://hackfusion.in/problem-statement) submission checklist: **one auto-resolved routine case**, **one sensitive human-review case**, and **one duplicate or escalation scenario**, with observability visible to judges.

## Prepare the lab (Linux)

From the repository root, with Python 3.11 venv and Node **24.x**:

```bash
chmod +x scripts/linux-lab.sh
./scripts/linux-lab.sh
```

Or reuse an existing marked database under `/tmp/samadhan-lab-run` and start services manually (see [Phase 10 startup](PHASE10_VOICE_AND_ACTIONS.md#local-startup)).

Enable trace dashboard access for the fictional officer (grants audit read):

```bash
export SAMADHAN_OFFICER_LAB=/tmp/samadhan-lab-run
export SAMADHAN_DATABASE_URL=sqlite://///tmp/samadhan-lab-run/fictional.sqlite
export PYTHONPATH="$(pwd)/services/api"
.venv/bin/python apps/officer-portal/dev/fictional_authority.py --enable-fictional-auditor
```

| Surface | URL |
|--------|-----|
| API docs | http://127.0.0.1:8000/docs |
| Citizen portal | http://127.0.0.1:5173 |
| Officer portal | http://127.0.0.1:5174 |

Officer sign-in: `officer@phase9.example.com` (password chosen at `--create-fictional-staff`).

---

## Scenario A — Routine auto-resolved service (tracking receipt)

**Judging goal:** Show policy-gated auto-resolution without closing the original grievance.

1. Citizen: register/sign in with a fictional `@phase9.example.com` email.
2. Open **Submit a grievance** — the **chat intake** thread greets you in the portal language. Send your complaint in the bottom composer (optional locality/taluka). Clarification questions appear as assistant messages; answers use the sticky composer.
3. Run **local analysis** (or guided workflow in the lab), **review preview**, and **confirm registration** for an ordinary English grievance (lights/parks style text).

Optional **Groq structured intake** (lab only, bounded fixtures):

```bash
export SAMADHAN_STRUCTURED_INTAKE=approved
export OPENAI_API_KEY=<your key>
# optional Groq fallback if OpenAI is down or unset:
export GROQ_API_KEY=<groq key>
# restart API via linux-lab.sh with those exports in lab.env
```

Citizen draft with exact fictional water text in **en / hi / mr** (`Fictional water issue`, etc.) shows **Structured summary (AI lab)**. Uses **OpenAI** first (`OPENAI_INTAKE_MODEL` defaults to `gpt-4o-mini`), then **Groq** on failure. Citizen must send `X-Structured-Intake-Consent: explicit`; complaint verbatim text never leaves the server—only coded projection reaches the model.
4. Officer: sign in → queue → **Classify and route** to *Fictional civic issue* → assign → start work.
5. Grant initial review if required:  
   `.venv/bin/python apps/officer-portal/dev/fictional_authority.py --grant-fictional-case <REFERENCE>`
6. Citizen: open the **original** case → **Prepare receipt request** → confirm via guided workflow or direct confirmation.
7. Show: new resolved **receipt** grievance; original case **status unchanged**; officer **Agent cockpit** shows policy reason `routine_auto_resolution_candidate` when category allows.
8. Citizen: **dispute** the receipt case → status **reopened** (dispute loop).

Evidence capture: `docs/JUDGING_FUNCTIONAL.md` (automated `browser_smoke.py` on Windows Edge).

---

## Scenario B — Sensitive case stays in human review

**Judging goal:** Sensitive / identity-hiding master flags forbid autonomous closure.

1. Route a case to a category with `is_sensitive=true` or register text that triggers `human_review_required`.
2. Officer **Agent cockpit** → **Category master policy gate** shows `restricted_category_policy`, **Autonomous close: Forbidden**.
3. Local inference advisory is **withheld** (policy gate).
4. Officer records human **route / resolve** decisions only after explicit confirmation.
5. Trace (with auditor enabled): filter by correlation UUID; show `privacy` / `human` nodes.

---

## Scenario C — Duplicate grouping or SLA escalation

Pick **one** path for the video:

### Duplicate path

1. Register two similar fictional complaints (same locality/theme).
2. Officer case → **Decision support** → **Duplicate review** → **Assess candidates**.
3. Accept pair with confirmed checkbox; show both references preserved.
4. Optional: assemble a reviewed group (three+ members with approved pairs).

### Escalation path

1. Officer case → **Decision support** → **SLA and escalation** → **Record assessment**.
2. **Propose escalation** → supervisor **accept** escalation.
3. Queue metrics show `pending_escalations` / SLA filters.

---

## What judges should see on the officer case page

- **Agent cockpit:** master-sheet policy gate, local inference (when allowed), SLA watch.
- **Decision support:** RAG advisory IDs, duplicate tools, SLA/escalation (tabs open by default on historical evidence).
- **Local case timeline** (Phase 11 lab + audit): graph nodes, correlation filter, tool outcomes.
- **Simulated notifications / work orders** (Phase 10 lab): mock webhook channel only.

---

## Submission artifacts

| Deliverable | Location |
|-------------|----------|
| README + architecture | `README.md`, `docs/ARCHITECTURE.md` |
| Demo script | This file |
| Observability | `docs/OBSERVABILITY.md` (+ live link when configured) |
| 2–5 min video | Record scenarios A + B + C |

Automated regression: `python -m pytest -v`, portal `npm test` under Node 24.