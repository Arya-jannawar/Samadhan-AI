# Local AI pilot decision and execution record

The owner approved the bounded CPU-only pilot on 28 December 2026. The scope is fictional, individually permitted local inputs, one loaded model at a time, at least 4 GiB of available RAM and 8 GiB of available space on D:. Maximum additional billing is USD 0. The existing product process, accounts, database, ports and provider policy are outside the pilot. The model adapters live under services/api/benchmarks and have no production HTTP routes.

## Acquisition inventory

Sizes below are compressed download bytes from upstream metadata. Model repositories, native runtime releases and the protected E5 manifests bind the artifacts. Metadata lookup transferred no case content.

| Component | Revision and artifact | Download bytes |
|---|---|---:|
| Text | Qwen/Qwen2.5-1.5B-Instruct-GGUF at 91cad51170dc346986eccefdc2dd33a9da36ead9, qwen2.5-1.5b-instruct-q4_k_m.gguf, SHA-256 6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e | 1,117,320,736 |
| Text engine | ggml-org/llama.cpp b13747, llama-b13747-bin-win-cpu-x64.zip, SHA-256 35421f4353be56745c2e6465d765b7551fcab62389ef39ce38bd83eceea3e19c | 27,795,074 |
| Speech | ggerganov/whisper.cpp at 5359861c739e955e79d9a303bcbc70fb988958b1, ggml-small.bin, SHA-256 1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b | 487,601,967 |
| Speech engine | ggml-org/whisper.cpp v1.8.3, whisper-bin-x64.zip, SHA-256 d824b1e37599f882b396e73f1ee0bfd5d0529f700314c48311dcbd00b803321d | 3,968,674 |
| Vectors | intfloat/multilingual-e5-small at 614241f622f53c4eeff9890bdc4f31cfecc418b3. Six digest-pinned model and tokenizer files | 492,794,646 |
| Vector runtime and isolated test environment | 68 Windows CPython 3.11 wheels in D:/Samadhan-RAG-Lab/e5-acquisition-inventory.json. SHA-256 of requirements-sqlite-e5.review.txt is 7104b27f26633cea6b4c18cfd2b11dddc5c310bcbb4b81756d29b77305a49320 | 204,514,260 |
| **Total** | All three models and runtime packages | **2,333,995,357** |

Text and speech use the installed HTTPX and Pydantic in the client and native executables only in the isolated lab. E5 pins torch 2.16.0+cpu, transformers 5.27.1, huggingface-hub 2.8.0, numpy 1.26.4, tokenizers 0.23.3 and safetensors 0.8.0. The complete transitive lock is separate. Its retained advisory review flags the development dependency pytest 8.4.2. An approved advisory disposition or reviewed amended lock and OS outbound denial are mandatory before E5 acquisition or installation. The six E5 file digests are also enforced inside E5Embedder.from_local.

Sources: [Qwen pinned model](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9), [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases/tag/b13747), [Whisper model](https://huggingface.co/ggerganov/whisper.cpp/blob/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-small.bin), [Whisper engine](https://github.com/ggml-org/whisper.cpp/releases/tag/v1.8.3), [E5 model](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3).

## Gates and local API

The machine has a 14-core Intel Core Ultra 5 125H, 15.43 GiB installed RAM and Intel Arc integrated graphics. The selected builds use CPU only. D: had over 107 GiB available. Observed available memory was approximately 2.38–2.45 GiB during initial checks. The 4 GiB gate is minimum headroom before acquisition and each run, not a measured peak. Recheck before starting each stage; stop on memory pressure, paging that impairs the running product, hash mismatch, missing policy, wrong model, listener identity mismatch or an external network attempt. Native resource use and latency are unmeasured.

Acquisition is inbound-only from the pinned publishers. Verify archive and model hashes before loading. Put artifacts in the private D: lab, mount verified assets read-only and deny outbound networking at the OS boundary during inference. Only an owned, isolated worker may listen on the fixed loopback ports. Verify its executable and model and ensure no pre-existing listener owns the port. Disable request body logging, prompt caching across users and audio conversion to disk. Send native stdout/stderr to a discard sink for private input. Keep raw text/audio and returned transcripts out of reports. Retain only approved aggregates after the authorized evaluation window. Access to independently reviewed inputs, ballot records and raw references is restricted to the data owner and their reviewers. No cloud account, API key, payment method or Langfuse integration is needed.

The text adapter uses /v1/chat/completions on loopback port 18291, a fixed model alias, 320 output tokens and no tool calls. A digest-bound roster permits only individually cleared ordinary fictional content. The caller must supply the current trusted ordinary category directory. Extracted text must occur in the input; a responsible department is looked up locally. A clarification field or abstention is advisory. Local speech uses /inference on port 18292, an in-memory bounded mono PCM WAV, an explicit language or auto detection for mixed speech. The client has no redirects, retries or cloud fallback. Text and speech transports require explicit isolated-lab enablement. Before portal wiring, validate the model identity, private lab, genuine output, editable transcript and existing per-request authorization. Existing frontend voice editing, consent, spoken questions and text fallback remain available.

Historical recommendations must go through the existing release service, approved source projections, verified resolutions, permissions and revocation checks. Exact E5 retrieval and versioned duplicate projection adapters already exist. Category, broad location, time and reviewed pair decisions govern grouping. A cosine similarity is an uncalibrated score; identities and SLA clocks stay separate.

## Independent comparison

Freeze two blind review ballots per language, have a distinct fluent adjudicator resolve disagreements and record permission for precisely the local task. Freeze the directory, input hashes, labels, incident-family split and normalization before predictions. Include separate code-mixed inputs, consented clips and independent transcripts, hard negative and positive incident pairs, and independently judged eligible historical precedents. The 30 previously proposed cases have no completed reviewer rows or adjudicated labels. The cross-language proposals share ten incident families. No approved audio is available. Do not treat missing modalities as negative examples.

The new paired scorer consumes four protected JSON files: a list of Label objects, a directory mapping category IDs to department IDs, and one list of Prediction objects for each arm. The schemas are in services/api/benchmarks/paired_intake.py. Each prediction binds to the same case ID and text digest. Preserve a failed observation with measured elapsed time for a failed call. Run python -m services.api.benchmarks.paired_intake --help from the repository root with services/api on PYTHONPATH. Supply each path and its separately frozen SHA-256. The output contains only aggregate counts, confusion cells, per-class scores, coverage, abstention, failures and nearest-rank latency per language. Existing retrieval and speech scorers compute ranking metrics and WER/CER from approved observations. Measure duplicate precision and recall on reviewed pairs and count missed candidates in the denominator.

The prior baseline was 517/800 correct on organizer synthetic cases. Same-category retrieval, scripted duplicate decisions and the single synthetic English utterance are engineering baselines. Report paired baseline and model results only on identical eligible independent inputs. No genuine model outcomes, model latency, independent quality estimate or new portal demonstration is recorded for this pilot.

## Initial preflight before the approved resume

The approved native staging command (tools/stage_native_model_pilot.py --stage) stopped before opening any network connection or creating the staging directory. The final acquisition check measured 2.52 GiB available RAM and 107.73 GiB free on D:. The native staging tool checks resource headroom, verifies the exact size and SHA-256, and refuses to replace a mismatched artifact. It does not acquire E5, install dependencies or activate a provider. Reuse the same owner approval when the thresholds are met and the intended scope remains unchanged.

Twenty focused tests passed with zero failures, errors or skips. The runs cover the new local model protocols, protected input and output checks, paired scores and the existing structured-intake policy; transports were intercepted. All 92 entries in the prior source inventory matched their recorded working-file SHA-256 or recorded absence. Historical full regression remains 574 passed and three skipped. New evidence in the sibling evidence directory: local-model-preparation.xml and model-pilot-readiness.json.

## Resumed technical pilot

The owner separately permitted one fictional English sentence, “The water pipe is leaking.”, and its locally synthesized recording. The source WAV SHA-256 is `a996ce830b6308976763238f7a9e193cd4ff7ebf15e2b0bdd7e5a757d51d536e`. The local speech worker converts that approved WAV from 22.05 kHz to 16 kHz mono PCM. Browser microphone recordings and free-form case text are outside this pilot.

The local worker uses a Windows AppContainer with zero capabilities. The supervisor queries the suspended process token before allowing it to execute, passes only selected environment variables and explicit standard handles, waits for exit, and records the Windows peak working set. A control process reached a loopback test listener and the restricted process could not. Each worker verifies the pinned release and weights. The model gets released when the native process exits. Cold-process latency includes loading and generation, while engine-reported timings describe individual stages.

The integrated portal demonstrations use a lab-only authenticated route with a fixed input ID and an explicit consent field. The officer action also requires a department role. The portals never send a case ID, complaint, location, uploaded file or arbitrary prompt to this route. Runs are serialized inside the single lab application, bounded by a timeout and are advisory only. The normal production router does not mount these endpoints.

For a previously staged local pilot, start the marked Windows rehearsal with `SAMADHAN_NATIVE_FIXTURE_PILOT=approved` in the launcher process environment. The launcher's default remains disabled. The citizen dashboard offers **Transcribe the fictional recording** and the department queue offers **Analyze the fictional sentence**. Each click starts a fresh CPU inference. To reproduce one task directly from the integration checkout in PowerShell:

```powershell
$env:PYTHONPATH = (Get-Location).Path + ';' + (Resolve-Path services/api).Path
.\.venv\Scripts\python.exe -B tools/run_native_pilot.py intake
.\.venv\Scripts\python.exe -B tools/run_native_pilot.py speech
```

Use these commands sequentially. The first unconstrained Qwen extraction proposed a span absent from the input and was withheld. Restricting the decoder to directory IDs and verbatim spans eliminated invented text but still allowed the wrong semantic role. On the approved sentence Qwen classified C003 and proposed “water pipe” as location and “leaking.” as onset. The final policy retains a location only when separately confirmed, and a date only when explicitly reported and validated. Both fields were withheld for this sentence. The filtered result still needs citizen clarification and an authorized routing decision. These development observations on one repeatedly inspected sentence cannot serve as independent evaluation.

### Measured results and validation

| Worker | Output on the single approved English fixture | Engine total | Cold process | Peak Windows working set |
|---|---|---:|---:|---:|
| Qwen 2.5 1.5B Instruct, Q4_K_M | C003; trusted directory maps it to D002. Description “pipe”. No validated location or date. | 8.15 s | 10.62 s | 1,814,708,224 bytes |
| Whisper small multilingual | “The water pipe is leaking.” | 9.48 s | 9.74 s | 805,171,200 bytes |

Measurements are individual observations under concurrent workstation activity. The cold process number excludes host-side file verification and HTTP overhead. The previous Windows recognizer transcribed the same synthetic utterance as “The water pipe easily king”. Whisper matched the approved reference on this clip. Independent accuracy, natural audio and code-mixed, Hindi and Marathi quality remain unmeasured.

Both models ran sequentially and exited. The authenticated Edge rehearsal also generated fresh Qwen and Whisper outputs through the officer and citizen portals. The citizen transcript was editable. The complete final Python run recorded 587 passed, three skips (two NumPy, one Windows symlink), zero failures and zero errors. Citizen 24/24, officer 13/13; both type checks, linters and builds passed. The exact production OpenAPI contract had 17 paths and 19 operations. After both portals restarted, all three readiness endpoints returned 200, unauthenticated pilot requests through both proxies returned 401, all 46 logical database tables matched and the protected signing key matched. SQLite integrity and foreign-key checks passed.

Local evidence files in the sibling evidence directory include native-intake.json, native-speech.json, native-intake-before-field-check.json, native-first-intake-attempt.json, native-final-regression.xml, native-portal-run.log, native-officer-intake.png, native-citizen-speech.png, native-isolation.json, native-approved-inputs.json and native-restart-after.json. E5 remains blocked under its separate dependency and network-isolation requirements. No model was connected to live citizen cases.
