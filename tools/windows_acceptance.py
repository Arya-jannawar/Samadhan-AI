"""Exercise launcher restart and authorization on a fresh, disposable Windows lab."""

import base64
import io
import json
import secrets
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import httpx
import jwt
from start_local import DEV, PYTHON, locked, prepare, servers


def verify():
    results = {}
    with (
        tempfile.TemporaryDirectory(prefix="samadhan-restart-") as folder,
        locked(Path(folder)) as lab,
    ):
        env = prepare(lab)
        staff = {"email": "officer@phase9.example.com", "password": secrets.token_urlsafe(24)}
        citizen = {"email": "restart@phase9.example.com", "password": secrets.token_urlsafe(24)}
        subprocess.run(
            [
                PYTHON,
                "-c",
                "import sys; from fictional_authority import setup; setup(sys.stdin.read())",
            ],
            input=staff["password"],
            text=True,
            env=env,
            cwd=DEV,
            check=True,
        )
        with httpx.Client(base_url="http://127.0.0.1:8190/api/v1/", trust_env=False) as client:

            def call(name, code, method, path, token=None, **kw):
                headers = kw.pop("headers", {})
                if token:
                    headers["Authorization"] = "Bearer " + token
                res = client.request(method, path, headers=headers, **kw)
                if res.status_code != code:
                    raise ValueError((name, code, res.status_code))
                results[name] = code
                return res.json()

            with servers(env):
                user = {**citizen, "display_name": "Restart fictional citizen"}
                uid = call("register", 201, "POST", "auth/register", json=user)["id"]
                call("duplicate_signup", 409, "POST", "auth/register", json=user)
                call(
                    "wrong_password",
                    401,
                    "POST",
                    "auth/login",
                    json={**citizen, "password": "invalid"},
                )
                call("missing_bearer", 401, "GET", "auth/me")
                token = call("citizen_login", 200, "POST", "auth/login", json=citizen)[
                    "access_token"
                ]
                other = call("staff_login", 200, "POST", "auth/login", json=staff)["access_token"]
                access = call("citizen_role", 200, "GET", "casework/access", token)
                assert not any(access[k] for k in ("departments", "audit", "admin"))
                from uuid import uuid4

                address = f"casework/departments/{uuid4()}/cases/{uuid4()}/automation-audit"
                call("citizen_audit_denied", 403, "GET", address, token)
                call("officer_without_audit_denied", 403, "GET", address, other)
                assert (
                    len(call("staff_role", 200, "GET", "casework/access", other)["departments"])
                    == 1
                )
                draft = call(
                    "create_draft",
                    201,
                    "POST",
                    "grievance-drafts",
                    token,
                    json={"complaint_text": "Fictional restart check", "language": "en"},
                )["id"]
                claims = jwt.decode(token, options={"verify_signature": False})
                claims.update(iat=int(time.time()) - 3600, exp=int(time.time()) - 1800)
                expired = jwt.encode(
                    claims, base64.urlsafe_b64decode(env["SAMADHAN_JWT_SECRET"]), algorithm="HS256"
                )
                call("expired_token", 401, "GET", "auth/me", expired)
                call("dictation_without_auth", 401, "POST", "voice/local-dictation?language=en")
                call(
                    "dictation_without_consent",
                    403,
                    "POST",
                    "voice/local-dictation?language=en",
                    token,
                )
                call(
                    "dictation_wrong_type",
                    415,
                    "POST",
                    "voice/local-dictation?language=en",
                    token,
                    headers={"X-Audio-Consent": "explicit"},
                )
                call(
                    "dictation_bad_audio",
                    422,
                    "POST",
                    "voice/local-dictation?language=en",
                    token,
                    headers={"X-Audio-Consent": "explicit", "Content-Type": "audio/wav"},
                    content=b"invalid",
                )
                installed = subprocess.check_output(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-NonInteractive",
                        "-Command",
                        "Add-Type -AssemblyName System.Speech; [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() | ForEach-Object { $_.Culture.TwoLetterISOLanguageName }",
                    ],
                    text=True,
                ).split()
                silence = io.BytesIO()
                with wave.open(silence, "wb") as wav:
                    wav.setparams((1, 2, 16000, 0, "NONE", "NONE"))
                    wav.writeframes(bytes(32000))
                for language in ("hi", "mr"):
                    if language not in installed:
                        answer = call(
                            "missing_recognizer_" + language,
                            422,
                            "POST",
                            "voice/local-dictation?language=" + language,
                            token,
                            headers={"X-Audio-Consent": "explicit", "Content-Type": "audio/wav"},
                            content=silence.getvalue(),
                        )
                        assert answer["type"].endswith("/language_unavailable")
            with servers(prepare(lab)):
                assert (
                    call("previous_token_after_restart", 200, "GET", "auth/me", token)["id"] == uid
                )
                assert (
                    call("draft_after_restart", 200, "GET", "grievance-drafts/" + draft, token)[
                        "id"
                    ]
                    == draft
                )
                call("staff_after_restart", 200, "POST", "auth/login", json=staff)
                call("citizen_after_restart", 200, "POST", "auth/login", json=citizen)
    return results


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps(verify(), indent=2) + "\n", "utf8")
