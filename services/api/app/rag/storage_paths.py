"""Reject symlinks and reparse points under an administrator-controlled local root."""

import ntpath
import os
import stat
from pathlib import Path, PureWindowsPath


def safe_path(path: Path, *, missing_leaf: bool = False, regular_file: bool = False) -> Path:
    if not path.is_absolute() or ".." in path.parts or str(path).startswith(("//", "\\\\")):
        raise ValueError("An absolute local path is required")
    is_reserved = getattr(ntpath, "isreserved", None)
    for part in (*reversed(path.parents), path):
        name = part.name
        reserved = is_reserved(name) if is_reserved else PureWindowsPath(name).is_reserved()
        if name and (":" in name or name.endswith((".", " ")) or reserved):
            raise ValueError("Invalid path component")
        try:
            info = part.lstat()
        except FileNotFoundError:
            if missing_leaf and part == path:
                return path
            raise
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError("Unsafe filesystem path")
        if part == path and regular_file and not stat.S_ISREG(info.st_mode):
            raise ValueError("A regular file is required")
    return path


def read_snapshot(path: Path, limit: int) -> bytes:
    """Read one bounded regular file; reject links and changes of file identity."""
    before = safe_path(path, regular_file=True).lstat()
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if (
            not os.path.samestat(before, opened)
            or opened.st_nlink != 1
            or not stat.S_ISREG(opened.st_mode)
            or opened.st_size > limit
        ):
            raise ValueError("Unsafe or oversized artifact")
        data = stream.read(opened.st_size + 1)
        after = safe_path(path, regular_file=True).lstat()
        if (
            len(data) != opened.st_size
            or not os.path.samestat(opened, after)
            or opened.st_mtime_ns != after.st_mtime_ns
        ):
            raise ValueError("Artifact changed during read")
    return data
