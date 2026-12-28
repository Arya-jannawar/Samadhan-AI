"""Windows zero-capability AppContainer for short-lived approved native pilot commands."""

import ctypes as c
import msvcrt
import os
import re
import subprocess
import tempfile
from contextlib import ExitStack
from ctypes import wintypes as w
from pathlib import Path
from time import perf_counter

ROOT = Path("D:/Samadhan-Local-Model-Pilot")
PROFILE = "SamadhanAI.LocalPilot"
P = c.c_void_p
SIZE = c.c_size_t
kernel = c.WinDLL("kernel32", use_last_error=True)
userenv = c.WinDLL("userenv", use_last_error=True)
security = c.WinDLL("advapi32", use_last_error=True)
psapi = c.WinDLL("psapi", use_last_error=True)


def api(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype = result
    fn.argtypes = list(args)
    return fn


def ok(value):
    if not value:
        raise c.WinError(c.get_last_error())
    return value


class Caps(c.Structure):
    _fields_ = [("sid", P), ("capabilities", P), ("count", w.DWORD), ("reserved", w.DWORD)]


class Startup(c.Structure):
    _fields_ = [
        ("cb", w.DWORD),
        ("reserved", P),
        ("desktop", P),
        ("title", P),
        *[(name, w.DWORD) for name in ("x", "y", "w", "h", "cols", "rows", "fill", "flags")],
        ("show", w.WORD),
        ("reserved2size", w.WORD),
        ("reserved2", P),
        ("stdin", P),
        ("stdout", P),
        ("stderr", P),
        ("attrs", P),
    ]


class Process(c.Structure):
    _fields_ = [("process", P), ("thread", P), ("pid", w.DWORD), ("tid", w.DWORD)]


class Counters(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("faults", w.DWORD),
        *[
            (n, SIZE)
            for n in (
                "peak_rss",
                "rss",
                "peak_paged",
                "paged",
                "peak_unpaged",
                "unpaged",
                "page",
                "peak_page",
            )
        ],
    ]


def run(exe, args, *, timeout=120):
    exe = Path(exe).resolve(strict=True)
    if not exe.is_relative_to(ROOT) or ROOT.resolve() != ROOT:
        raise ValueError("Executable outside staging")
    sid = P()
    create_profile = api(
        userenv,
        "CreateAppContainerProfile",
        c.c_long,
        w.LPCWSTR,
        w.LPCWSTR,
        w.LPCWSTR,
        P,
        w.DWORD,
        P,
    )
    hr = create_profile(PROFILE, PROFILE, PROFILE, None, 0, c.byref(sid)) & 0xFFFFFFFF
    if hr == 0x800700B7:
        hr = api(userenv, "DeriveAppContainerSidFromAppContainerName", c.c_long, w.LPCWSTR, P)(
            PROFILE, c.byref(sid)
        )
    if hr:
        raise OSError("Cannot establish restricted AppContainer")
    with ExitStack() as stack:
        stack.callback(api(security, "FreeSid", P, P), sid)
        sidstr = w.LPWSTR()
        ok(api(security, "ConvertSidToStringSidW", w.BOOL, P, P)(sid, c.byref(sidstr)))
        stack.callback(api(kernel, "LocalFree", P, P), c.cast(sidstr, P))
        access = sidstr.value + ":(OI)(CI)(RX)"
        current_acl = subprocess.check_output(["icacls", str(ROOT)])
        if access.encode("ascii") not in current_acl:
            subprocess.run(["icacls", str(ROOT), "/grant", "*" + access],
                           stdout=subprocess.DEVNULL, check=True)
        caps = Caps(sid, None, 0, 0)
        size = SIZE()
        init = api(kernel, "InitializeProcThreadAttributeList", w.BOOL, P, w.DWORD, w.DWORD, P)
        init(None, 2, 0, c.byref(size))
        attrs = c.create_string_buffer(size.value)
        ok(init(attrs, 2, 0, c.byref(size)))
        stack.callback(api(kernel, "DeleteProcThreadAttributeList", None, P), attrs)
        update = api(kernel, "UpdateProcThreadAttribute", w.BOOL, P, w.DWORD, SIZE, P, SIZE, P, P)
        ok(update(attrs, 0, 0x20009, c.byref(caps), c.sizeof(caps), None, None))
        null = stack.enter_context(open(os.devnull, "r+b", buffering=0))
        out = stack.enter_context(tempfile.TemporaryFile("w+b"))
        err = stack.enter_context(tempfile.TemporaryFile("w+b"))
        handles = (w.HANDLE * 3)(
            msvcrt.get_osfhandle(null.fileno()),
            msvcrt.get_osfhandle(out.fileno()),
            msvcrt.get_osfhandle(err.fileno()),
        )
        for h in handles:
            os.set_handle_inheritable(h, True)
            stack.callback(os.set_handle_inheritable, h, False)
        ok(update(attrs, 0, 0x20002, c.byref(handles), c.sizeof(handles), None, None))
        startup = Startup(
            cb=c.sizeof(Startup),
            flags=0x100,
            stdin=handles[0],
            stderr=handles[2],
            stdout=handles[1],
            attrs=c.cast(attrs, P),
        )
        process = Process()
        command = c.create_unicode_buffer(subprocess.list2cmdline([str(exe), *args]))
        safe_env = {
            k: os.environ[k]
            for k in (
                "SystemRoot",
                "windir",
                "USERPROFILE",
                "LOCALAPPDATA",
                "APPDATA",
                "TEMP",
                "TMP",
                "SystemDrive",
                "ProgramData",
                "ProgramFiles",
                "PUBLIC",
            )
            if k in os.environ
        }
        env = c.create_unicode_buffer(
            "\0".join(f"{k}={v}" for k, v in sorted(safe_env.items(), key=lambda t: t[0].upper()))
            + "\0\0"
        )
        create = api(
            kernel,
            "CreateProcessW",
            w.BOOL,
            w.LPCWSTR,
            w.LPWSTR,
            P,
            P,
            w.BOOL,
            w.DWORD,
            P,
            w.LPCWSTR,
            P,
            P,
        )
        ok(
            create(
                str(exe),
                command,
                None,
                None,
                True,
                0x08080404,
                env,
                str(exe.parent),
                c.byref(startup),
                c.byref(process),
            )
        )
        close = api(kernel, "CloseHandle", w.BOOL, P)
        stack.callback(close, process.process)
        stack.callback(close, process.thread)
        terminate = api(kernel, "TerminateProcess", w.BOOL, P, w.UINT)
        wait = api(kernel, "WaitForSingleObject", w.DWORD, P, w.DWORD)
        try:
            token = P()
            ok(
                api(security, "OpenProcessToken", w.BOOL, P, w.DWORD, P)(
                    process.process, 8, c.byref(token)
                )
            )
            stack.callback(close, token)
            info = api(security, "GetTokenInformation", w.BOOL, P, c.c_int, P, w.DWORD, P)
            buf = c.create_string_buffer(512)
            used = w.DWORD()
            for kind, expected in ((29, 1), (30, 0)):
                ok(info(token, kind, buf, c.sizeof(buf), c.byref(used)))
                if w.DWORD.from_buffer(buf).value != expected:
                    raise RuntimeError("Worker isolation check failed")
            start = perf_counter()
            if api(kernel, "ResumeThread", w.DWORD, P)(process.thread) != 1:
                raise RuntimeError("Worker failed to resume")
            if wait(process.process, int(timeout * 1000)) != 0:
                raise TimeoutError("Pilot worker exceeded time limit")
            elapsed = perf_counter() - start
            memory = Counters(size=c.sizeof(Counters))
            ok(
                api(psapi, "GetProcessMemoryInfo", w.BOOL, P, P, w.DWORD)(
                    process.process, c.byref(memory), c.sizeof(memory)
                )
            )
            status = w.DWORD()
            ok(api(kernel, "GetExitCodeProcess", w.BOOL, P, P)(process.process, c.byref(status)))
            if status.value:
                raise RuntimeError(f"Native worker exited with status {status.value:#x}")
            out.seek(0)
            raw = out.read(512 * 1024 + 1)
            if len(raw) > 512 * 1024:
                raise ValueError("Unexpected worker output size")
            err.seek(0)
            diagnostic = err.read(512 * 1024).decode("utf8", "replace")
            times = {}
            for key, value in re.findall(
                r"(?m)^.*?:\s*(prompt eval|eval|load|sample|encode|decode|total) time\s*=\s*([0-9.]+) ms",
                diagnostic,
            ):
                times[key] = float(value)
            return raw.decode("utf8"), dict(
                native_timing_ms=times,
                cold_process_ms=1000 * elapsed,
                peak_working_set_bytes=memory.peak_rss,
                appcontainer=True,
                capability_count=0,
            )
        finally:
            if wait(process.process, 0) != 0:
                terminate(process.process, 1)
                wait(process.process, 5000)
