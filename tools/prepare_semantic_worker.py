"""Refresh the read-only E5 worker code and verified model in the isolated pilot root."""

import hashlib
import json
import shutil
from pathlib import Path

from native_pilot_sandbox import ROOT
from semantic_pilot import ROSTER_DIGEST, approved_corpus
from stage_native_model_pilot import verify_resources

from app.rag.embeddings import MODEL, REVIEWED_ARTIFACTS


def prepare():
    verify_resources()
    repo = Path(__file__).resolve().parents[1]
    lab = Path("D:/Samadhan-RAG-Lab")
    root = ROOT / "e5-python"
    if root.resolve() != root or not (root / "sites/transformers").is_dir():
        raise ValueError("Missing verified E5 staging environment")
    manifest = json.loads((lab / "e5-artifacts.review.json").read_text("utf-8-sig"))
    if (
        manifest["revision"] != MODEL.model_revision
        or {f["name"]: f["sha256"] for f in manifest["files"]} != REVIEWED_ARTIFACTS
    ):
        raise ValueError("E5 manifest changed")
    dest = root / "model"
    dest.mkdir(exist_ok=True)
    for name, expected in REVIEWED_ARTIFACTS.items():
        src = lab / "models" / name
        target = dest / name
        if src.resolve() != src or target.resolve() != target:
            raise ValueError("Unexpected model path")
        with src.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError("Source digest mismatch")
        if not target.exists():
            with src.open("rb") as inp, target.open("xb") as out:
                shutil.copyfileobj(inp, out)
        with target.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError("Staged digest mismatch")
    if {p.name for p in dest.iterdir()} != REVIEWED_ARTIFACTS.keys():
        raise ValueError("Unexpected model files")
    _, _, roster = approved_corpus(lab / "offline-input/labels.json")
    data = json.dumps(roster, sort_keys=True, ensure_ascii=False).encode()
    if hashlib.sha256(data).hexdigest() != ROSTER_DIGEST:
        raise ValueError("Unexpected roster")
    from run_native_pilot import STATEMENTS, directory

    catalog = dict(passages={k: v[0] for k, v in directory().items()}, queries=STATEMENTS)
    catalog_bytes = json.dumps(catalog, sort_keys=True, ensure_ascii=False).encode()
    if (
        hashlib.sha256(catalog_bytes).hexdigest()
        != "ecec72db160e44a1a3ca1bef4aaa13b83ecbea3d042b136682c6371774721592"
    ):
        raise ValueError("Catalog changed")
    for path, raw in [
        (root / "catalog.json", catalog_bytes),
        (root / "roster.json", data),
        (root / "manifest.json", json.dumps(manifest).encode()),
    ]:
        if path.resolve() != path:
            raise ValueError("Unexpected staging path")
        path.write_bytes(raw)
    code = root / "code"
    for rel in (
        "app/rag/embeddings.py",
        "app/rag/storage_paths.py",
        "app/rag/contracts.py",
        "e5_pilot_worker.py",
    ):
        source = repo / ("services/api" if rel.startswith("app/") else "tools") / rel
        target = code / rel
        if target.resolve() != target:
            raise ValueError("Unexpected code path")
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source, target)


if __name__ == "__main__":
    prepare()
