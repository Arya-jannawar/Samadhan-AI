# Local historical RAG data pipeline

## Import and approval

The authentic CSV files and original dataset guide were unavailable during implementation. Validate the guide, columns and the isolated import before any real indexing. Expected source counts are 20 departments, 30 categories and 800 historical grievances. Preserve source IDs and provenance in SQL. The completed import's history-file checksum and count bind an official approval snapshot to the import. The importer does not approve evidence.

An owner-controlled manifest supplies the full historical UUID roster, including UUIDs with no approval and those with revoked approval. Each entry records the historical UUID, document revision, approved field codes and exact text digest, dataset and policy versions, approval status, and expected SQL category and historical department. The historical department can differ from the category's default. A rebuild checks the complete SQL roster. An empty roster requires an explicit empty assertion. A complete nonempty roster can also produce zero eligible documents when every entry is excluded or revoked. Prior generations are preserved in both cases. A change in approved text or policy requires an explicitly reviewed manifest update and fresh provenance.

The projection allows only `issue_type`, `sanitized_summary` and `verified_resolution`. The reviewer must remove names, identifiers, contact details, identity documents and precise addresses. Text is Unicode and single-line, so reviewed Marathi, Hindi and English text can be preserved. SHA-256 binds the exact UTF-8 field rendering. The digest is an integrity check within a trusted local approval record. Category sensitivity and identity-hiding flags must both be explicitly false in current SQL. Indexing and retrieval never read unrestricted `source_payload`. Store the manifest outside Git with administrator-controlled writes. Restrict read access to the local processing accounts.

## Embedding, generation and recovery

`E5Embedder.embed_passages()` and `embed_query()` use matching CPU model identity, 384 dimensions, and separate E5 prefixes. A trusted artifact manifest pins the immutable E5 revision and the exact Safetensors and tokenizer files and hashes. Inputs are bounded and outputs are checked for cardinality, shape, dimensions, finite real values and a nonzero norm. The local Transformers encoder uses ordered tokenizer batches, attention-mask pooling, and normalization.

Chroma receives vectors and allowlisted UUID/provenance/digest metadata. Both create and get explicitly disable Chroma's default embedding function. The collection uses cosine distance. The adapter validates returned IDs, metadata, distances, counts and duplicates, then orders by descending similarity and ascending UUID. The local snapshot size is capped at 10,000 and request top-k at 50.

Keep the vector root on local NTFS with restricted ACLs. A writer holds an OS-owned process lock, compares the current generation to the caller's expected generation, builds a new complete directory, writes a manifest marker and revalidates approval and SQL before replacing the small active pointer atomically. A reader opens an immutable generation; retrieval verifies the generation again before releasing evidence. Failed initial builds leave readiness unavailable or not ready; a failed replacement keeps the last published pointer. Retain previous and failed directories for owner-led recovery. Health validates the pointer and marker. A real engine read is needed to verify storage integrity. The deployment must prevent concurrent manual writes to the root; path checks do not protect a directory writable by an adversary. Validate abrupt power loss and restart on real Chroma before operational use.

## Dependency approval proposal

Use a disposable Python 3.11 x64 venv on D. At inspection, the Intel Core Ultra 5 125H had 14 cores and 18 logical processors, with 16 GiB installed RAM and approximately 2.3 GiB free on the final check. D had about 114 GiB free and C about 3.8 GiB. A small CPU model is a reasonable test candidate after freeing RAM and bounding tests. Measure first-load, batch and Chroma peak RAM before approval. The installed Python 3.11 toolchain has CPU PyTorch, Transformers, Hugging Face Hub and NumPy. Chroma, a repository venv and the pinned E5 artifact snapshot were unavailable. A Hub cache and a pip cache were present. The project suite ran with the existing Python 3.14 development environment.

| Component | Proposed Windows Python 3.11 package | Download and license notes |
| --- | --- | --- |
| Vector store | `chromadb==1.3.5` | Windows x64 abi3 wheel about 21 MiB, Apache-2.0. Includes native ONNX Runtime, grpcio and orjson dependencies and telemetry-related packages. |
| CPU runtime | `torch==2.9.0+cpu` | Windows x64 CPython 3.11 wheel from the official CPU index, BSD-style license. The CPython 3.11 x64 CPU wheel is approximately 104 MiB before extraction. |
| Model loader | `transformers==4.57.1` | About 11 MiB, Apache-2.0. Compatible with the proposed Hub, Tokenizers and Safetensors pins by published requirements. |
| Artifact tooling | `huggingface-hub==0.35.3` | About 0.54 MiB, Apache-2.0. Includes the platform-specific hf-xet dependency where selected. |
| Numeric arrays | `numpy==1.26.4` | CPython 3.11 x64 wheel about 15 MiB, BSD-3-Clause with bundled notices. |
| Optional experiment | `sentence-transformers==5.1.2` | About 0.47 MiB, Apache-2.0. Adds SciPy, scikit-learn and Pillow. The implementation uses Transformers directly. |

These are candidate pins. Validate the full resolver output under Python 3.11 against the backend manifest, the selected transitive wheels and licenses, and applicable Microsoft x64 v14 C++ runtime requirements before locking or installing. Preserve the existing backend FastAPI, Pydantic, HTTPX and Uvicorn constraints. Review telemetry, set Chroma anonymized telemetry off and explicitly deny outbound network access in runtime tests.

See the [Chroma release](https://pypi.org/project/chromadb/1.3.5/), [Chroma collections](https://cookbook.chromadb.dev/core/collections/), [PyTorch CPU wheels](https://download.pytorch.org/whl/cpu/torch/), [Transformers release](https://pypi.org/project/transformers/4.57.1/), [Hub release](https://pypi.org/project/huggingface-hub/0.35.3/), [NumPy release](https://pypi.org/project/numpy/1.26.4/), [Sentence Transformers release](https://pypi.org/project/sentence-transformers/5.1.2/), [Microsoft v14 runtime](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist).

After owner approval only, run from the repository root using PowerShell. These commands are proposed and were not executed.

```powershell
$ragLab = 'D:\Samadhan-RAG-Lab'
New-Item -ItemType Directory -Force -Path "$ragLab\tmp" | Out-Null
$env:TEMP = "$ragLab\tmp"
$env:TMP = $env:TEMP
$env:PIP_CACHE_DIR = "$ragLab\pip-cache"
$env:HF_HOME = "$ragLab\hf-cache"
$env:TORCH_HOME = "$ragLab\torch-cache"
py -3.11 -m venv "$ragLab\venv"
$ragPython = "$ragLab\venv\Scripts\python.exe"
& $ragPython -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.9.0+cpu'
& $ragPython -m pip install -e '.[dev]' 'chromadb==1.3.5' 'transformers==4.57.1' 'huggingface-hub==0.35.3' 'numpy==1.26.4' 'tokenizers==0.22.1' 'safetensors==0.6.2'
& $ragPython -m pip check
# Optional, after separate approval
# & $ragPython -m pip install 'sentence-transformers==5.1.2'
```

Use model `intfloat/multilingual-e5-small` at revision `614241f622f53c4eeff9890bdc4f31cfecc418b3` (MIT). The Safetensors weight is about 449 MiB by repository metadata, plus tokenizer files. Stage via the approved Hub CLI using that exact revision and explicit file selection. Verify against independently reviewed digests before copying only the approved files into the immutable local model directory. Keep CLI cache metadata outside the loaded model directory. The model and vector roots, caches, manifests, and temporary databases belong outside Git. For runtime, set `HF_HUB_OFFLINE=1`, pass only verified local artifacts, disable telemetry and run under OS-level outbound denial. [Pinned E5 model](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3) and [Hub offline mode](https://huggingface.co/docs/huggingface_hub/en/package_reference/environment_variables#hf_hub_offline).

## Runtime acceptance after approval

- Resolve and freeze the complete dependency set in the disposable Python 3.11 environment. Record wheel hashes, transitive licenses, native DLL loading and `pip check` results. Verify model files against trusted hashes before instantiating the model. Corrupt one copy and verify it is rejected before loading.
- With outbound access denied at the OS boundary, run genuine Marathi, Hindi and English fictional queries and passages at batch sizes 1 and 16. Verify prefix handling, expected order, vector dimensions, finiteness and normalization. Record peak memory. Probe for outbound attempts and inspect only allowlisted diagnostics.
- Exercise real Chroma with the default embedding function disabled, explicit vectors, category and department filters, cosine conversion, restart persistence and concurrent readers and writers. Verify interrupted initial builds, failed publication and stale publishers preserve the established pointer semantics. Test controlled recovery from a corrupt pointer on disposable storage.
- After original guide and dataset validation, review the complete official roster and sample privacy projections before embedding any authentic material. Evaluate retrieval quality and refusal behavior separately from fixture test results.
