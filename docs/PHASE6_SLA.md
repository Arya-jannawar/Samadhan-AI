# Individual grievance SLA intelligence

## Clock and policy

The category master supplies days, default priority and responsible department. Operational holidays, pauses and reset rules require owner confirmation. The isolated policy uses elapsed 24-hour UTC days, an effective-from inclusive and effective-until exclusive interval, and a versioned category/department binding. The default policy catalogue is empty.

The first authorized assessment binds a matching policy to the initial server status event of a confirmed draft. Registration must follow confirmation, match its owner and have a continuous event history through the current state. Ambiguous dates, future events, missing policies or more than 512 events yield insufficient information. The first GET cannot create a clock. The original registration and deadline survive reassignment, reopening, policy edits and duplicate withdrawal. An authorized adjustment appends a new deadline, policy basis and audit against the expected adjustment version.

At 80% consumption the clock is approaching its deadline. Resolution exactly at the deadline is within SLA. Any positive overrun is a breach. Resolution freezes elapsed time at the verified resolution event. Reopening resumes measurement from the original registration. Remaining and overdue seconds are nonnegative.

## Historical and predictive inputs

A trusted, server-injected historical source can supply fictional review observations scoped by department and optionally category. Eligible observations require explicit privacy clearance, an approver and a fresh observation less than 365 days old. Completed durations additionally require a human officer resolution and a distinct attester. Unresolved cases are counted separately. Demo resolutions do not enter the completed denominator. With at least five completed observations, the service returns counts in four duration buckets (up to one day, over one through three, over three through seven, over seven), median, nearest-rank P90 and completed-case breach rate. The result includes sample counts, provenance and latest eligible observation time. Censoring limits interpretation. No official history adapter is configured.

The provisional scoring policy weights consumed time at 65%, category priority at 15%, lifecycle status at 10%, and verified historical breach rate and workload at 5% each. Available weights are renormalized. Default moderate and high thresholds are 0.45 and 0.72. High risk on an active, unbreached clock means at risk. Actual breaches and completed outcomes carry no future breach score. The response identifies available contributions, missing signals and model limitations. The score has no probability or accuracy interpretation.

For ranking, each available verified severity, urgency, safety and log-scaled affected-population signal has a weight of 0.25 relative to the risk score. Actual breaches have a priority floor of 0.90. Missing information supplies no invented signal. Group size and complaint count do not enter scoring. Ties sort by individual grievance ID. The summary ranks the authorized page or reviewed group only.

## Isolated v1 routes

| Method | Path relative to /api/v1 | Result |
|---|---|---|
| GET | /grievances/{gid}/sla | Current scoped calculation |
| POST | /grievances/{gid}/sla/assessments | Bind or refresh and retain a snapshot |
| GET | /grievances/{gid}/sla/alerts | Current open alert conditions |
| GET | /departments/{dep}/sla | Ranked authorized page |
| GET | /duplicate-groups/{group_id}/sla | Revalidated individual clocks |
| POST | /grievances/{gid}/sla/escalations | Create or find an eligible proposal |
| GET | /sla/escalations/{pid} | Original assessment and current proposal state |
| POST | /sla/escalations/{pid}/review | Versioned verdict and mock action |

A bounded server caller can invoke `SlaService.department(..., refresh=True, correlation=...)` for up to 50 records per page. Use an authorized staff identity and validated correlation ID. Repeated evaluation records assessments but keeps one open alert per grievance and condition. A changed context retires an obsolete alert on refresh. Current reads filter obsolete conditions. Alert kinds explain approaching deadline, elevated risk, actual breach, insufficient policy/clock information and pending escalation review.

A breach or high predicted risk creates a reviewable proposal. Proposal identity binds grievance and lifecycle versions, department, deadline, policy, risk band and non-time factors. The reviewer needs current update permission and a distinct department review mandate. Review checks current eligibility and the pending version, then commits the audit and disposition together. Competing reviewers can receive a conflict. An approved disposition returns a typed mock supervisor-review action with delivery set to `not_dispatched`. There is no automatic reassignment, closure or external work order.

## Security, integration and acceptance

Each member of a reviewed duplicate group retains its own reference, deadline and decision history. Current membership, scope and privacy are checked within the transaction. Sensitive, uncertain and human-review-restricted cases remain hidden. Operational calls accept no complaint text, client-supplied risk factors or client-supplied registration times. Audit events carry human actor, reason and request correlation ID. SQLite serializes evaluation using an immediate transaction; large batches may contend for its writer lock.

The risk-engine and historical-source interfaces support future validated implementations. A future Phase 7 orchestrator can request a scoped assessment and consume the typed verdict. Human decision authority, transactional auditing and delivery approval remain separate gates. No scheduler, external tracing, notification provider, production router or operational mandate is enabled here.

Before activation, approve calendar/start/adjustment rules, historical processing purpose and review authority, real signal provenance, scoring and fairness evaluation, PostgreSQL migrations, locks, maintenance privileges and recovery. Establish notification and human operations controls. Earlier offline E5, multilingual evaluation, historical approval and duplicate activation requirements remain open.

## Local engineering acceptance

The Python 3.11.9 repository virtual environment ran all 465 collected cases against foundation commit `650326896bc9dec743ca741b25ef935891930616` with the three reviewed fixture and setup corrections. The suite completed in 619.03 seconds with 462 passed, 3 skipped and zero failures. The 68 warnings concerned the Starlette test client and SQLAlchemy's deprecated `Result.tuples()` method.

| Skipped case | Reason |
|---|---|
| `test_symlink_rejected_where_supported` | Windows disallowed symlink creation in this session. |
| `test_filtered_exact_search[numpy]` | The selected accelerator requires optional NumPy, absent in the core environment. |
| `test_mixed_query_parity_across_batches` | Cross-scorer comparison requires optional NumPy. |

The 201 candidate files matched SHA-256 fingerprint `57103e1d822b018a7b23ab4fe6b96ffffbc17274f2d52717e11268016a39fb16` before execution and after moving the generated test report outside the repository. This acceptance entry was added afterward. Ruff, Git whitespace checks and pip dependency checks passed. Production OpenAPI exposed zero recommendation, duplicate or SLA route operations. Hosted CI and the operational gates above remain separate acceptance steps.
