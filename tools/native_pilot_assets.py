"""Verify the staged native bundles and extract only the selected CPU worker and DLLs."""

import hashlib
import shutil
import zipfile
from pathlib import PurePosixPath

from stage_native_model_pilot import ARTIFACTS, ROOT


def verify(path, size, digest):
    if path.resolve(strict=True) != path or path.stat().st_size != size:
        raise ValueError("Unexpected artifact path or length")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Unexpected artifact digest")


def provision(task):
    if task not in ("intake", "speech"):
        raise ValueError("Unknown pilot task")
    model, bundle = ARTIFACTS[:2] if task == "intake" else ARTIFACTS[2:]
    for name, _, size, digest in (model, bundle):
        verify(ROOT / name, size, digest)
    targets = (
        ("llama-completion.exe", "llama-cli.exe") if task == "intake" else ("whisper-cli.exe",)
    )
    dest = ROOT / (task + "-worker")
    dest.mkdir(exist_ok=True)
    if dest.resolve() != dest:
        raise ValueError("Unexpected executable directory")
    with zipfile.ZipFile(ROOT / bundle[0]) as archive:
        files = [i for i in archive.infolist() if not i.is_dir()]
        worker = next(
            (i for t in targets for i in files if PurePosixPath(i.filename).name == t), None
        )
        if worker is None:
            raise ValueError("Worker missing from verified release")
        parent = PurePosixPath(worker.filename).parent
        members = [
            i
            for i in files
            if PurePosixPath(i.filename).parent == parent
            and (i == worker or i.filename.lower().endswith(".dll"))
        ]
        expected = {PurePosixPath(i.filename).name for i in members}
        if len(members) != len(expected) or any(p.name not in expected for p in dest.iterdir()):
            raise ValueError("Unexpected native worker files")
        for i in members:
            file = dest / PurePosixPath(i.filename).name
            if file.resolve() != file:
                raise ValueError("Invalid native worker path")
            with archive.open(i) as src:
                if file.exists():
                    with file.open("rb") as current:
                        if (
                            hashlib.file_digest(src, "sha256").digest()
                            != hashlib.file_digest(current, "sha256").digest()
                        ):
                            raise ValueError("Native component changed")
                else:
                    with file.open("xb") as out:
                        shutil.copyfileobj(src, out)
    return dest / PurePosixPath(worker.filename).name, ROOT / model[0]
