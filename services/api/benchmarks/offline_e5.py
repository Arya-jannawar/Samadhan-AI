"""Explicit opt-in pytest plugin for the OS-isolated, read-only E5 lab."""

import hashlib
import json
import os
import re
import sys
from pathlib import Path

from app.rag.embeddings import Artifact, E5Embedder, ModelArtifacts
from app.rag.storage_paths import safe_path


def pytest_addoption(parser):
    parser.addoption("--verified-model-directory", required=True)
    parser.addoption("--trusted-model-manifest", required=True)
    parser.addoption("--evaluation-labels")
    parser.addoption("--evaluation-output")


def encoder(config):
    if any(
        os.environ.get(k) != "1"
        for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY")
    ):
        raise RuntimeError("Offline lab configuration required")
    directory = safe_path(Path(config.getoption("--verified-model-directory")))
    path = safe_path(Path(config.getoption("--trusted-model-manifest")), regular_file=True)
    if path.is_relative_to(directory):
        raise RuntimeError("Independent manifest required")
    manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    return E5Embedder.from_local(
        directory,
        ModelArtifacts(manifest["revision"], tuple(Artifact(**x) for x in manifest["files"])),
    )


def pytest_configure(config):
    def guard(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            raise PermissionError("Offline Python network guard")

    sys.addaudithook(guard)


def verify_wheelhouse(root, inventory, lock):
    """All inputs come from an owner-approved, protected acquisition bundle."""
    rows = json.loads(safe_path(inventory, regular_file=True).read_text(encoding="utf-8-sig"))

    def canonical(pin):
        name, sep, rest = pin.partition("==")
        if not sep or not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise ValueError("Expected a single pinned wheel hash")
        return re.sub(r"[-_.]+", "-", name.lower()) + sep + rest

    pins = {
        canonical(line.strip())
        for line in safe_path(lock, regular_file=True).read_text(encoding="utf-8-sig").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    expected = {r["filename"] for r in rows}
    if (
        not rows
        or len(rows) != len(expected)
        or pins
        != {canonical(f"{r['name']}=={r['version']} --hash=sha256:{r['sha256']}") for r in rows}
    ):
        raise ValueError("Incomplete or inconsistent acquisition lock")
    root = safe_path(root)
    if {p.name for p in root.iterdir()} != expected:
        raise ValueError("Wheelhouse inventory mismatch")
    for r in rows:
        filename = r["filename"]
        if Path(filename).name != filename or not filename.endswith(".whl"):
            raise ValueError("Invalid wheel name")
        with safe_path(root / filename, regular_file=True).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != r["sha256"]:
                raise ValueError("Wheel hash mismatch")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    for arg in ("wheelhouse", "inventory", "lock"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    verify_wheelhouse(args.wheelhouse, args.inventory, args.lock)
