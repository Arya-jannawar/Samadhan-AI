"""Read-only AppContainer entry point. Accepts no text, file or network arguments."""

import hashlib
import json
import os
import sys
from pathlib import Path
from time import perf_counter


def main():
    root = Path(sys.executable).parent
    name, expected = {
        (): ("roster.json", "4885741abc34953ab572cda53a59e9a5497f56b506f296da7584c4e0a73d4455"),
        ("--catalog",): (
            "catalog.json",
            "ecec72db160e44a1a3ca1bef4aaa13b83ecbea3d042b136682c6371774721592",
        ),
    }[tuple(sys.argv[1:])]
    raw = (root / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Unapproved local E5 payload")
    roster = json.loads(raw)
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        TOKENIZERS_PARALLELISM="false",
        USE_TORCH="1",
    )
    start = perf_counter()
    import torch

    from app.rag.embeddings import Artifact, E5Embedder, ModelArtifacts

    torch.set_num_threads(4)
    manifest = json.loads((root / "manifest.json").read_text("utf-8-sig"))
    model = E5Embedder.from_local(
        root / "model",
        ModelArtifacts(manifest["revision"], tuple(Artifact(**f) for f in manifest["files"])),
        supervisor_checked_volume=Path(root.anchor),
    )
    if not model.verified_local:
        raise ValueError("Unverified local E5")
    ready = perf_counter()
    output = {}
    times = {}
    for group, rows in roster.items():
        begin = perf_counter()
        if group == "queries":
            vectors = [model.embed_query(t) for t in rows.values()]
        else:
            texts = tuple(rows.values())
            vectors = [
                v for i in range(0, len(texts), 16) for v in model.embed_passages(texts[i : i + 16])
            ]
        output[group] = dict(zip(rows, vectors, strict=True))
        times[group] = 1000 * (perf_counter() - begin)
    print(
        json.dumps(
            dict(vectors=output, load_ms=1000 * (ready - start), batch_ms=times),
            separators=(",", ":"),
        )
    )


if __name__ == "__main__":
    main()
