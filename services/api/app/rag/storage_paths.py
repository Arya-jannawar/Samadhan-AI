"""Reject symlinks and reparse points under an administrator-controlled local root."""

import ntpath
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
