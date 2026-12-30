# HackFusion demo script (Team BedRock)

See [the subsequent local multilingual and semantic validation](SEMANTIC_MULTILINGUAL_VALIDATION.md) for the current judging controls, measured language probes and evaluation limits.

This walkthrough matches the [HackFusion problem statement](https://hackfusion.in/problem-statement) submission checklist: **one auto-resolved routine case**, **one sensitive human-review case**, and **one duplicate or escalation scenario**, with observability visible to judges.

## Windows recording sequence (about three minutes)

Use the integration checkout. Keep the existing citizen workspace for normal use. For a recording, use a separate marked fictional rehearsal as described in [Windows judging guide](PRODUCT_READINESS.md). Use the references printed for that rehearsal. Open the [citizen portal](http://127.0.0.1:5193) and the [officer portal](http://127.0.0.1:5194) in separate browser profiles.

| Time | Operator action | Evidence to show |
|---|---|---|
| 0:00–0:35 | Enter a fictional water complaint in citizen chat. Analyze, supply missing details, preview and confirm. | The citizen controls registration. Short or ambiguous text stays in review. If demonstrating speech, obtain consent, edit the local transcript and confirm the text. |
| 0:35–1:25 | Open the seeded C028 correction request. Confirm the request concerning the authorized parent. Show the recorded transfer, automatic fulfillment of the correction, and citizen acceptance. | The routine service is correcting the routing. Both records have their own references. Physical remediation still needs investigation. |
| 1:25–1:55 | Open the seeded C017 case as an authorized reviewer. Inspect the policy panel and audit. | The current privacy flags require human review. Restricted text and model advisory are withheld. |
| 1:55–2:35 | Open the seeded duplicate roster, assess and review the three pairs, and inspect their group. Open the SLA case and inspect the breach and proposed escalation. | Separate references, version-checked human review, a real database group and an alert under the fictional rehearsal clock. |
| 2:35–3:00 | Open the department workflow monitor and select the recorded case run. Inspect stages, timing, outcomes and the local action history. | Distinguish local inference, policy checks, simulated delivery and human decisions. Show the officer advisory score as uncalibrated. |

A coordinator can also demonstrate an unclassified case using the [department referral and designation instructions](LOCAL_DESK_REVIEW.md). Use a fictional water case for the recording. Demo actions do not authorize access to existing citizen records.

Structured provider intake is lab-only. Before a request, the service checks ownership, version, editable state, verified ordinary policy, human-review hold, explicit consent and exact fictional fixture eligibility. Provider transport tests used interception. A matching phrase cannot waive the policy gate. No live provider evidence is available for this revision.

Do not present previous judging media as footage of the integrated UI. The prior three privately inspected Langfuse traces belong to the prior pilot; any new trace transmission or public sharing requires separate approval.

### WhatsApp sandbox and SLA monitor

In the marked officer lab, sign in to the citizen portal and open **Submit a grievance → WhatsApp sandbox**. Enter a fictional message in English, Hindi or Marathi, optionally using the existing lab dictation controls to edit a transcript before sending. Saving creates a draft, and a retry of the same message ID under the same account returns that draft. Use the standard draft screen to analyze it, answer follow-up questions, preview and confirm. Use the tracking reference to revisit the case and see its updates in the portal. This sandbox uses the signed-in account as its identity and has no WhatsApp network connection. It accepts text, including edited dictation, and does not receive media or send outbound messages.

On the draft screen, **Supporting file** accepts one fictional PDF, PNG or JPEG up to 2 MiB. Replacing or removing the file invalidates an earlier confirmation preview. After confirmation, the file appears on the owner's tracking page and on eligible officers' case pages. The lab stores bytes in SQLite, forces attachments to download, and keeps them out of model inputs and traces. Format checks are not a malware scanner. Use only fictional files in the disposable lab.

To refresh SLA alerts automatically in the same fictional lab, run the following from the repository root with the lab database and Python environment configured. Replace the two UUIDs with the IDs of the authorized staff account and its department. The command works with the existing reviewed catalog policies and real UTC time. Use the existing controlled-clock rehearsal to demonstrate a predictable near-deadline case.

```bash
.venv/bin/python apps/officer-portal/dev/monitor_sla.py --actor STAFF_UUID --department DEPARTMENT_UUID --interval 300
```

Omit `--interval` to run a single sweep, for example from an operating system scheduler. The monitor records assessments and updates the existing officer alerts. Repeated sweeps keep a single active alert for each applicable condition. Escalation decisions remain with authorized officers, and the monitor sends no external notifications.

### Optional CPU model demonstration on Windows

Use the isolated, authenticated pilot on a machine with its verified assets staged and sufficient available RAM. On the officer queue choose **Analyze the fictional sentence**. Show the proposed category, the directory's responsible department, and any fields that still need citizen confirmation. This action leaves the case database untouched. Once the worker exits, open the citizen dashboard and choose **Transcribe the fictional recording**. The transcript is editable. Both demonstrations use the single owner-permitted English fixture. Show elapsed time including model loading and disclose the absence of independent language-quality measurements. [Local pilot scope and measured results](LOCAL_MODEL_PILOT.md).


## Feature 14 — Evaluation & Demo Readiness Checklist

1. Run `.venv\Scripts\python.exe services/api/benchmarks/feature14_eval.py` to refresh `docs/evaluation_results.json` from an isolated temporary SQLite database and read-only organizer datasets (`D:\HackFusion 4\Deatils`).
2. Sign in to the **Officer Portal** as Senior/Admin and open **Management → Integrations** (`/admin/integrations`) and **Management → Evaluation** (`/admin/evaluation`) to inspect live health cards, dataset integrity, RAG Recall@5/MRR, NLU accuracy, API latency benchmarks, and honest known limitations.
3. Demonstrate **Anonymous Submission** via `/api/v1/privacy/anonymous/submit` and **WhatsApp / Omnichannel** intake without exposing PII or bypassing human-review gates.
