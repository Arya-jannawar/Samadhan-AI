# Functional judging candidate

Local branch `judging/functional-completion` starts at accepted milestone `bdc10bb022f0b05c59606742f341b47384f1050a`. The separately published workflow-registration merge is `1b4c54be79249744c6883efdf5c03c366fca2579`. Hosted results belong to the accepted milestone. The new candidate runs in the marked, loopback-only officer laboratory.

## An administrative grievance the service can fulfill

An authenticated citizen who needs a replacement tracking receipt for an existing ordinary grievance opens that case and chooses **Prepare receipt request**. The server checks ownership and permission, creates a separate typed request and binds it to the original tracking reference. Only a positive capability returned by the owner-scoped backend shows the preparation button. The citizen previews and confirms the draft either directly or through the guided LangGraph session. The graph recognizes the server-classified service before generic incident questions. Both entry points call the same transactional confirmation service. Fulfillment delivers the digital document into the owner's durable resolution history. The original grievance retains its ID, status, owner and SLA. This service makes no finding about repairs, liability or satisfaction.

The issued receipt contains the SQL-backed original reference and a unique audit identifier. The resolution decision, system-authored status event and optional simulated notification are written in the registration transaction. An audit failure rolls that transaction back. An existing confirmation token replay returns the existing grievance. The original case remains distinct when another matching request is routed for review. A citizen can accept a resolution or dispute it and reopen the new case.

| Check | Effect |
|---|---|
| Fictional lab service policy | The marked lab seeds a dedicated category with both privacy flags explicitly false, a responsible department and Boolean auto-resolution permission. The default app has no receipt service. |
| Owner and source provenance | The original must be confirmed by its owner and currently visible with ordinary privacy policy, a matching department and no unresolved review or reopened status. |
| Exact service scope | The server creates and classifies a fixed receipt-request draft. Typing the same words in a free-text grievance confers no authority. Edits or clarification invalidate eligibility. |
| Duplicate or uncertain evidence | An active pending or accepted duplicate relationship on the original blocks issuance. A preceding matching receipt grievance prevents a second automatic issue. The system retains references and leaves uncertain submissions in review. |
| Citizen rights | Access to the document is owner-scoped. A system resolution is displayed separately from a human decision. The citizen retains the existing version-bound accept and dispute operations. |

## Comparison with the supplied master

Section H asks for one auto-resolved routine grievance. The Safety & Policy Enforcement panel also requires the supplied Category Master, independent privacy flags and a confidence threshold for automatic decisions. The local receipt fulfills an actual administrative request. Coverage of the combined organizer requirement remains **partial**.

Review of all 30 supplied master rows (SHA-256 `ac74d7cf079cba9f1d4d668151be216285b42eac82a6e021c1fd0c6404e74c94`) found 25 true auto-resolution flags and five false. No row names replacement grievance tracking receipts. C013 is a delayed certificate or record service under Revenue (D006). Issuance of an existing grievance reference supplies no evidence that a delayed Revenue service was fulfilled. C028 requires an actual wrong-department complaint and evidence of corrected routing under District Coordination (D020). The demonstrated receipt supplies neither. The two rows require configured policy and human/customer confirmation for closure. The data alone authorize no extension to these categories. No historical grievances were imported in this review.

The fixture uses deterministic checks without a model confidence threshold. A supplied-category demonstration would need an eligible case, the corresponding authoritative fulfillment evidence and approved decision policy. The tone score measures sentiment only. Organizer acceptance of the narrower receipt example remains open.

## Local officer inference

The case detail request first checks the officer's current department authority and both live and snapshot privacy flags. The advisory is withheld for restricted or review-required cases. System-authored receipt templates do not supply evidence about a citizen's feelings.

For eligible English statements, the backend ranks sentences by cosine similarity to the document's term-frequency centroid and returns the highest-ranked source sentence. A separate three-class multinomial Naive Bayes model estimates expressed sentiment. It fits equal-prior class word counts from twelve explicitly authored development phrases, with additive smoothing of 0.5 and a cap of two occurrences per observed word. At least two distinct vocabulary matches and a winning normalized score of 0.70 are required. Version 2 abstains on recognized negation and contrast markers, explicit uncertainty cues, questions, weak evidence and vocabulary evidence for both positive and negative tone. These lexical checks cannot recognize every negation, mixed statement or sarcasm. Unsupported language, non-ASCII input, empty input and inputs over 4,000 characters return an unavailable state. The implementation uses only the Python standard library.

The confidence field is the selected class's normalized model score. No independent calibration or held-out accuracy estimate exists. The small vocabulary and conservative language checks limit coverage, and mixed tone or sarcasm can be misclassified. Summary and tone are advisory. Neither can authorize an operational action. The core model has no network client, credentials, model downloads or external retention. A successful model read records only the local model identifier, correlation, coded outcome and optional tone score in the scoped audit trail. A local inference error exposes a generic state. Privacy denial and model abstention have separate presentations.

## Contract and data review

The ordinary application still exposes the literal 17 paths and 19 HTTP operations. A separate comparison loaded the accepted factory from a local Git archive and the candidate factory in fresh processes. Their complete production OpenAPI documents compared equal. The isolated lab adds one operation, `POST /api/v1/casework/mine/{gid}/receipt-draft`. It accepts the authenticated owner and original case ID, takes no user-supplied policy or outcome, returns a DraftView, and fails closed if the resource is unavailable. Existing lab operation specifications compared equal. Runtime case detail additionally returns an advisory state and optional model fields. The citizen resolution view includes the server-computed receipt_available capability; case history adds actor provenance. Existing receipt and audit tables, the decision uniqueness constraint and the owner-resolution contract are reused. Alembic head remains `b1ae729cf830`.

## Reproduce the demonstration

With the repository's installed Python 3.11 environment, both portals' reviewed node_modules and Edge, run the following from the repository root. Use a new local evidence directory. The harness owns the fictional lab, creates temporary credentials and stops the processes it started. Its temporary database, browser profile and logs are private working material.

~~~powershell
$judgingEvidence = Join-Path $env:TEMP ('samadhan-judging-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $judgingEvidence | Out-Null
.\.venv\Scripts\python.exe -B apps/officer-portal/dev/browser_smoke.py $judgingEvidence
~~~

The rehearsal signs into both portals, checks local workflow events and correlation filtering, opens the seeded English lighting complaint and inspects its actual inference output. From the original case in the citizen portal it prepares and confirms a separate receipt request through the guided workflow, checks the issued reference and resolved status, then submits a dispute and checks that the request reopens. The two relevant captures are `officer-inference.png` and `automatic-receipt.png`.

For focused integration and failure scenarios run `python -m pytest services/api/tests/test_judging.py`. For full regression use `python -m pytest -rs`. The functional judging film reuses earlier fictional scenes for the sensitive and duplicate cases. The newer service and inference scenes were captured from the running candidate. Historical Langfuse payloads cover the original three traces only.
## Observed fictional model outputs

| Input | Summary selected by the model | Tone | Model score |
|---|---|---|---|
| The park lights failed last night. Residents are upset and frustrated about repeated delays. The park lights remain dark. | The park lights failed last night. | negative | 0.9895 |
| I am delighted and grateful. | I am delighted and grateful. | positive | 0.8049 |
| I am neither happy nor pleased. | I am neither happy nor pleased. | abstained | unavailable |
| Not happy about this. | I am neither happy nor pleased. | I am neither happy nor pleased. | abstained | unavailable |
| Not happy about this. | abstained | unavailable |

These are executed engineering examples. The officer card rounds its score to two decimal places. The 30 multilingual proposals and six earlier fixtures retain their original evaluation status.
