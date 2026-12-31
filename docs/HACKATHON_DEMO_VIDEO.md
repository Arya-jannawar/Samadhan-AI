# Hackathon demo video (2–5 minutes)

Record after `bash scripts/linux-lab.sh` with optional `SAMADHAN_STRUCTURED_INTAKE=approved` and Langfuse keys in `.env`.

## Scenario 1 — Routine grievance (auto-routed / low-touch)

1. Citizen portal: demo login → intake chat or guided draft (English or Hindi/Marathi text).
2. Confirm preview (category, location, urgency) → receive reference number.
3. Officer portal: locate the case, optional workflow run, route or investigate if needed.
4. Show policy gate passed for non-sensitive category.

## Scenario 2 — Sensitive case (human review)

1. Open seeded case **C017** (sensitive workplace grievance) on officer queue.
2. Show **human review required**, no auto-close, policy panel flags.
3. Officer retains case in review queue (do not auto-resolve).

## Scenario 3 — Duplicate or escalation

**Duplicates:** Find the two **MG Road ward 12** pipeline demos → run duplicate detection → accept pair → show group with separate references.

**Escalation:** Officer SLA view with live policy clock (`SAMADHAN_LIVE_POLICY=1`) → breach or at-risk alert → escalation proposal.

## Submission checklist

- [Demo video (Google Drive)](https://drive.google.com/file/d/1GOV5uodEj6g61ZwmwAJItlc8FlgWMSVQ/view)
- GitHub repo with README quick start
- Langfuse public project URL (if configured)
- This video uploaded per HackFusion portal instructions