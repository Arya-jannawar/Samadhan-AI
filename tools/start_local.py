"""Supervise the loopback Windows demonstration. Run from any directory."""

import argparse
import base64
import json
import msvcrt
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv/Scripts/python.exe"
DEV = ROOT / "apps/officer-portal/dev"
DEFAULT = Path(os.environ["LOCALAPPDATA"]) / "SamadhanAI" / "judging"
KEY_SCRIPT = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$scope = [Security.Cryptography.DataProtectionScope]::CurrentUser
$file = $env:SAMADHAN_KEY_FILE
if (!(Test-Path -LiteralPath $file)) {
  $bytes = New-Object byte[] 48
  $random = [Security.Cryptography.RandomNumberGenerator]::Create()
  $random.GetBytes($bytes)
  $random.Dispose()
  $sealed = [Security.Cryptography.ProtectedData]::Protect($bytes, $null, $scope)
  [IO.File]::WriteAllBytes($file + '.new', $sealed)
  [IO.File]::Move($file + '.new', $file)
}
$bytes = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($file), $null, $scope)
[Console]::Write([Convert]::ToBase64String($bytes))
"""


def environment(folder):
    key = subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", KEY_SCRIPT],
        env={**os.environ, "SAMADHAN_KEY_FILE": str(folder / "signing-key.dpapi")},
    ).decode("ascii")
    if len(base64.b64decode(key, validate=True)) < 32:
        raise ValueError("Invalid local signing key")
    return dict(
        os.environ,
        SAMADHAN_ENVIRONMENT="development",
        SAMADHAN_AUTH_ENABLED="true",
        SAMADHAN_DATABASE_URL="sqlite:///" + (folder / "fictional.sqlite").as_posix(),
        SAMADHAN_OFFICER_LAB=str(folder),
        SAMADHAN_JWT_SECRET=key,
        PYTHONPATH=str(ROOT / "services/api"),
        PYTHONDONTWRITEBYTECODE="1",
    )


def prepare(folder, organizer=None):
    env = environment(folder)
    subprocess.run([PYTHON, "-m", "alembic", "upgrade", "head"], env=env, cwd=ROOT, check=True)
    if organizer:
        subprocess.run([PYTHON, DEV / "import_demo.py", organizer], env=env, cwd=ROOT, check=True)
    return env


@contextmanager
def locked(folder):
    folder = folder.resolve()
    if folder.is_relative_to(ROOT) or (
        folder.exists() and any(folder.iterdir()) and not (folder / ".fictional-lab").is_file()
    ):
        raise ValueError("Choose a new external directory or an existing marked demo directory")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".fictional-lab").touch(exist_ok=True)
    with (folder / ".launcher.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        yield folder


@contextmanager
def servers(env):
    for port in (8190, 5193, 5194):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind(("127.0.0.1", port))
    ui_env = {
        **os.environ,
        "VITE_CASEWORK_ENABLED": "true",
        "VITE_WORKFLOW_ENABLED": "true",
        "VITE_PHASE10_LAB": "true",
        "VITE_PHASE11_LAB": "true",
        "VITE_LOCAL_DICTATION": "true",
        "VITE_NATIVE_FIXTURE_PILOT": "true" if env.get("SAMADHAN_NATIVE_FIXTURE_PILOT") == "approved" else "false",
        "SAMADHAN_LOCAL_PORTS": "judging",
        "VITE_API_BASE_URL": "/api/v1",
    }
    children = []
    try:
        children.append(
            subprocess.Popen(
                [
                    PYTHON,
                    "-m",
                    "uvicorn",
                    "officer_lab:create_officer_lab",
                    "--factory",
                    "--app-dir",
                    str(DEV),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8190",
                    "--no-proxy-headers",
                    "--no-access-log",
                ],
                cwd=ROOT,
                env=env,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
        )
        for portal in ("citizen-portal", "officer-portal"):
            app = ROOT / "apps" / portal
            children.append(
                subprocess.Popen(
                    [
                        shutil.which("node"),
                        "node_modules/vite/bin/vite.js",
                        "--host",
                        "127.0.0.1",
                        "--strictPort",
                    ],
                    cwd=app,
                    env=ui_env,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                )
            )
        deadline = time.monotonic() + 45
        for port in (8190, 5193, 5194):
            while True:
                if any(p.poll() is not None for p in children):
                    raise RuntimeError("A service stopped during startup")
                try:
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/api/v1/health/ready", timeout=2
                    ) as response:
                        if response.status == 200 and isinstance(json.load(response), dict):
                            break
                except (OSError, ValueError):
                    pass
                if time.monotonic() > deadline:
                    raise RuntimeError(f"Readiness failed on port {port}")
                time.sleep(0.25)
        yield children
    finally:
        for child in reversed(children):
            if child.poll() is not None:
                continue
            try:
                child.send_signal(signal.CTRL_BREAK_EVENT)
                child.wait(timeout=4)
            except (OSError, subprocess.TimeoutExpired):
                # A process started without a console cannot receive console events.
                if child.poll() is None:
                    subprocess.run(
                        ["taskkill.exe", "/PID", str(child.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=10,
                    )
                child.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT)
    parser.add_argument("--organizer-dir", type=Path)
    parser.add_argument(
        "--new-rehearsal",
        action="store_true",
        help="Create a separate fictional scenario workspace and prompt for two passwords",
    )
    parser.add_argument(
        "--rehearsal-audit",
        action="store_true",
        help="Give the new fictional staff account the administrator/audit role in this rehearsal",
    )
    parser.add_argument("--provision-staff", action="store_true")
    parser.add_argument("--provision-reviewer", nargs=2, metavar=("DEPARTMENT_CODE", "NEW_STAFF_EMAIL"),
                        help="Create a distinct duty reviewer for one existing local department")
    parser.add_argument(
        "--grant-fictional-case",
        metavar="REFERENCE",
        help="Grant the fictional officer case-scoped review of an unassigned fictional case",
    )
    parser.add_argument("--check", action="store_true", help="Verify startup and shut down")
    args = parser.parse_args()
    signal.signal(signal.SIGBREAK, signal.default_int_handler)
    if args.rehearsal_audit and not args.new_rehearsal:
        parser.error("Audit setup applies only to a fresh fictional rehearsal")
    if args.new_rehearsal:
        if args.provision_staff or args.grant_fictional_case or args.data_dir != DEFAULT:
            parser.error("A new rehearsal creates its own workspace and staff")
    if args.provision_reviewer and (args.provision_staff or args.new_rehearsal):
        parser.error("Provision a department reviewer separately")
    if args.new_rehearsal or args.provision_staff or args.provision_reviewer:
        import tkinter

        from password_dialog import request_passwords

        roles = ("Citizen", "Officer") if args.new_rehearsal else ("Officer",)
        try:
            passwords = request_passwords(roles)
        except tkinter.TclError:
            parser.exit(1, "The password dialog requires an interactive Windows desktop.\n")
        if passwords is None:
            parser.exit(1, "Account setup cancelled.\n")
    if args.new_rehearsal:
        args.organizer_dir = args.organizer_dir or ROOT.parent / "Deatils"
        DEFAULT.parent.mkdir(parents=True, exist_ok=True)
        args.data_dir = Path(tempfile.mkdtemp(prefix="rehearsal-", dir=DEFAULT.parent))
    if args.provision_reviewer:
        folder = args.data_dir.resolve(strict=True)
        required = (".fictional-lab", "fictional.sqlite", "signing-key.dpapi")
        if folder.is_relative_to(ROOT) or not all((folder / name).is_file() for name in required):
            parser.error("Reviewer provisioning requires an existing external local workspace")
        department, email = args.provision_reviewer
        subprocess.run([PYTHON, "-c",
                        "import json, sys; from fictional_authority import provision_reviewer; "
                        "provision_reviewer(*json.load(sys.stdin))"], cwd=DEV, env=environment(folder),
                       input=json.dumps([email, department, passwords.pop()]), text=True, check=True)
        print("Department reviewer created.")
        return
    with locked(args.data_dir) as folder:
        env = prepare(folder, args.organizer_dir)
        if args.provision_staff:
            subprocess.run(
                [
                    PYTHON,
                    "-c",
                    "import json,sys; from fictional_authority import setup; setup(json.load(sys.stdin))",
                ],
                cwd=DEV,
                env=env,
                input=json.dumps(passwords.pop()),
                text=True,
                check=True,
            )
        if args.new_rehearsal:
            print(f"New fictional rehearsal: {folder}", flush=True)
            (folder / ".browser-scenario").touch()
            subprocess.run(
                [PYTHON, DEV / "prepare_rehearsal.py"],
                input=json.dumps(passwords),
                text=True,
                env=env,
                cwd=ROOT,
                check=True,
            )
            staff_password = passwords[1]
            del passwords
            if args.rehearsal_audit:
                subprocess.run(
                    [PYTHON, DEV / "fictional_authority.py", "--enable-fictional-auditor"],
                    env=env,
                    cwd=ROOT,
                    check=True,
                )
        if args.grant_fictional_case:
            subprocess.run(
                [
                    PYTHON,
                    DEV / "fictional_authority.py",
                    "--grant-fictional-case",
                    args.grant_fictional_case,
                ],
                env=env,
                cwd=ROOT,
                check=True,
            )
        with servers(env) as children:
            if args.new_rehearsal:
                import httpx

                record = folder / "scenario.json"
                fixture = json.loads(record.read_text("utf8"))
                with httpx.Client(
                    base_url="http://127.0.0.1:8190/api/v1/", trust_env=False, timeout=15
                ) as client:
                    login = client.post(
                        "auth/login",
                        json={"email": "officer@phase9.example.com", "password": staff_password},
                    )
                    login.raise_for_status()
                    del staff_password
                    event = client.post(
                        "workflows",
                        json={"kind": "grievance", "resource": fixture["parent"]},
                        headers={"Authorization": "Bearer " + login.json()["access_token"]},
                    )
                    del login
                    event.raise_for_status()
                    fixture["run"] = event.json()["run"]
                    fixture["correlation"] = event.headers["X-Correlation-ID"]
                    record.write_text(json.dumps(fixture, indent=2), "utf8")
                    print("Recorded local workflow run " + fixture["run"])
            print(
                f"Ready. Citizen http://127.0.0.1:5193   Officer http://127.0.0.1:5194\nData: {folder}",
                flush=True,
            )
            if not args.check:
                while all(p.poll() is None for p in children):
                    time.sleep(0.5)
                raise RuntimeError("A service exited")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
