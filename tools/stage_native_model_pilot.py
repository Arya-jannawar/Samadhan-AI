"""Stage only the four approved native pilot files on D:, subject to live resource gates."""

import argparse
import ctypes
import hashlib
import os
import shutil
import tempfile
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

GIB = 1 << 30
ROOT = Path("D:/Samadhan-Local-Model-Pilot")
ARTIFACTS = (
    (
        "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf",
        1117320736,
        "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    ),
    (
        "llama-b13747-bin-win-cpu-x64.zip",
        "https://github.com/ggml-org/llama.cpp/releases/download/b13747/llama-b13747-bin-win-cpu-x64.zip",
        27795074,
        "35421f4353be56745c2e6465d765b7551fcab62389ef39ce38bd83eceea3e19c",
    ),
    (
        "ggml-small.bin",
        "https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-small.bin",
        487601967,
        "1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b",
    ),
    (
        "whisper-bin-x64.zip",
        "https://github.com/ggml-org/whisper.cpp/releases/download/v1.8.3/whisper-bin-x64.zip",
        3968674,
        "d824b1e37599f882b396e73f1ee0bfd5d0529f700314c48311dcbd00b803321d",
    ),
)


class MemoryStatus(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
        (name, ctypes.c_ulonglong)
        for name in (
            "total",
            "available",
            "page_total",
            "page_free",
            "virtual_total",
            "virtual_free",
            "extended",
        )
    ]


def verify_resources():
    if os.name != "nt":
        raise RuntimeError("Windows acquisition host required")
    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise RuntimeError("Cannot verify available memory")
    disk = shutil.disk_usage(ROOT.anchor).free
    if status.available < 4 * GIB or disk < 8 * GIB:
        raise RuntimeError(
            f"Pilot paused: available RAM {status.available / GIB:.2f} GiB; disk {disk / GIB:.2f} GiB"
        )
    return status.available, disk


class PublisherRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        host = url.hostname or ""
        allowed = host in {
            "github.com",
            "release-assets.githubusercontent.com",
            "huggingface.co",
        } or host.endswith(".hf.co")
        if (
            not allowed
            or url.scheme != "https"
            or url.username
            or url.password
            or url.port not in (None, 443)
        ):
            raise ValueError("Unapproved distribution host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def stage():
    verify_resources()
    ROOT.mkdir(exist_ok=True)
    if ROOT.resolve() != ROOT:
        raise ValueError("Unexpected staging directory")
    for name, url, size, expected in ARTIFACTS:
        verify_resources()
        dest = ROOT / name
        if dest.exists():
            if dest.resolve() != dest:
                raise ValueError("Unexpected staging file")
            with dest.open("rb") as stream:
                if (
                    dest.stat().st_size != size
                    or hashlib.file_digest(stream, "sha256").hexdigest() != expected
                ):
                    raise ValueError("Existing artifact differs from approval")
            continue
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as out:
                temp = Path(out.name)
                digest = hashlib.sha256()
                total = 0
                with build_opener(ProxyHandler({}), PublisherRedirect()).open(
                    url, timeout=60
                ) as source:
                    while block := source.read(1024 * 1024):
                        total += len(block)
                        if total > size:
                            raise ValueError("Artifact exceeds approved size")
                        if total % (32 * 1024 * 1024) == 0:
                            verify_resources()
                        digest.update(block)
                        out.write(block)
                if total != size or digest.hexdigest() != expected:
                    raise ValueError("Artifact integrity mismatch")
            temp.rename(dest)  # Windows rejects an existing destination.
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage", action="store_true", help="Acquire the approved native artifacts"
    )
    args = parser.parse_args()
    try:
        if args.stage:
            stage()
        else:
            available, disk = verify_resources()
            print(f"Preflight passed: {available / GIB:.2f} GiB RAM, {disk / GIB:.2f} GiB disk")
    except (OSError, ValueError, RuntimeError) as exc:
        if isinstance(exc, (ValueError, RuntimeError)):
            parser.exit(2, str(exc) + "\n")
        parser.exit(2, "Native artifact acquisition unavailable.\n")
