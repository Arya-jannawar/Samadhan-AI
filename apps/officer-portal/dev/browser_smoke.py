"""Windows Edge fictional end-to-end smoke test. Run at repo root with a new artifact directory."""

import base64
import json
import os
import secrets
import shutil
import socket as network
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

if __name__ != "__main__":
    raise ImportError("Run this local smoke harness as a script")

for port_number in (8290, 5293, 5294):
    with network.socket() as probe:
        probe.setsockopt(network.SOL_SOCKET, network.SO_EXCLUSIVEADDRUSE, 1)
        probe.bind(("127.0.0.1", port_number))

repo = Path.cwd()
lab = Path(sys.argv[1])
tmp = Path(tempfile.mkdtemp(dir=lab))
portal = repo / "apps/citizen-portal"
officer = repo / "apps/officer-portal"
(tmp / ".fictional-lab").touch()
env = dict(
    os.environ,
    SAMADHAN_OFFICER_LAB=str(tmp),
    SAMADHAN_LOCAL_PORTS="browser-test",
    VITE_CASEWORK_ENABLED="true",
    VITE_PHASE10_LAB="true",
    VITE_PHASE11_LAB="true",
    SAMADHAN_DATABASE_URL="sqlite:///" + (tmp / "fictional.sqlite").as_posix(),
    SAMADHAN_AUTH_ENABLED="true",
    SAMADHAN_JWT_SECRET=base64.b64encode(secrets.token_bytes(48)).decode(),
    PYTHONPATH=str(repo / "services/api"),
    PYTHONDONTWRITEBYTECODE="1",
    VITE_WORKFLOW_ENABLED="true",
    VITE_LOCAL_DICTATION="true",
)
python = str(repo / ".venv/Scripts/python.exe")
procs = []


def start(args, cwd, log):
    f = (tmp / log).open("w")
    procs.append(
        subprocess.Popen(
            args, cwd=cwd, env=env, stdout=f, stderr=f, creationflags=subprocess.CREATE_NO_WINDOW
        )
    )


def wait(fn, title):
    deadline = time.monotonic() + 26
    while time.monotonic() < deadline:
        try:
            result = fn()
            if result:
                return result
        except (ConnectionError, OSError):
            pass
        time.sleep(0.15)
    raise RuntimeError(title)


def request(url):
    return urllib.request.urlopen(url, timeout=2).read()


try:
    subprocess.run([python, "-m", "alembic", "upgrade", "head"], env=env, check=True)
    if len(sys.argv) == 3:
        subprocess.run([python, str(officer / "dev/import_demo.py"), sys.argv[2]], env=env, check=True)
    start(
        [
            python,
            "-m",
            "uvicorn",
            "officer_lab:create_officer_lab",
            "--factory",
            "--app-dir",
            str(officer / "dev"),
            "--host",
            "127.0.0.1",
            "--port",
            "8290",
            "--no-access-log",
        ],
        repo,
        "api.log",
    )
    start(
        [
            shutil.which("node"),
            str(portal / "node_modules/vite/bin/vite.js"),
            "--bypass-lock",
            "--host",
            "127.0.0.1",
        ],
        portal,
        "vite.log",
    )
    start(
        [
            shutil.which("node"),
            str(officer / "node_modules/vite/bin/vite.js"),
            "--bypass-lock",
            "--host",
            "127.0.0.1",
        ],
        officer,
        "officer.log",
    )
    wait(lambda: request("http://127.0.0.1:5294/"), "officer startup")
    wait(lambda: request("http://127.0.0.1:8290/api/v1/health/ready"), "backend startup")
    wait(lambda: request("http://127.0.0.1:5293/"), "frontend startup")
    profile = tmp / "edge"
    start(
        [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "--headless=new",
            *(["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
               "--use-file-for-fake-audio-capture=" + str(Path(os.environ["SAMADHAN_TEST_WAV"]).resolve())]
              if os.environ.get("SAMADHAN_TEST_WAV") else []),
            "--disable-gpu",
            "--no-first-run",
            "--disable-background-networking",
            "--remote-debugging-port=0",
            "--user-data-dir=" + str(profile),
            "about:blank",
        ],
        tmp,
        "edge.log",
    )
    port = wait(
        lambda: (profile / "DevToolsActivePort").read_text().splitlines()[0], "browser startup"
    )
    pages = json.loads(request("http://127.0.0.1:" + port + "/json/list"))
    socket = connect(
        next(p["webSocketDebuggerUrl"] for p in pages if p["type"] == "page"),
        max_size=16000000,
        legacy=True,
    )
    seq = 0

    def cmd(method, **params):
        global seq
        seq += 1
        socket.send(json.dumps(dict(id=seq, method=method, params=params)))
        while True:
            event = json.loads(socket.recv(timeout=12))
            if event.get("id") == seq:
                if "error" in event:
                    raise RuntimeError(event["error"])
                return event["result"]

    def js(expression):
        return cmd("Runtime.evaluate", expression=expression, returnByValue=True)["result"].get(
            "value"
        )

    def find(text):
        return (
            'Array.from(document.querySelectorAll("button,a")).find(e=>e.textContent.trim()==='
            + json.dumps(text)
            + "&&e.getClientRects().length&&!e.matches(':disabled'))"
        )

    def click(text):
        query = find(text)
        wait(lambda: js("!!(" + query + ")"), text)
        js(query + ".click()")

    def field(sel, value):
        wait(lambda: js("!!document.querySelector(" + json.dumps(sel) + ")"), sel)
        js("document.querySelector(" + json.dumps(sel) + ").focus()")
        cmd("Input.insertText", text=value)

    def heading(text):
        wait(
            lambda: js(
                'Array.from(document.querySelectorAll("h1,h2")).some(e=>e.textContent.trim()==='
                + json.dumps(text)
                + ")"
            ),
            text,
        )

    def capture_page(filename):
        (lab / filename).write_bytes(base64.b64decode(cmd("Page.captureScreenshot", format="png")["data"]))

    def accessibility_probe():
        wait(lambda: js('!!document.querySelector("a:is([href=\'#main\'],[href=\'#content\'])")'), "skip navigation")
        cmd("Emulation.setEmulatedMedia", features=[{"name":"prefers-reduced-motion","value":"reduce"}])
        assert js('matchMedia("(prefers-reduced-motion: reduce)").matches')
        # Some routed pages focus main on mount. Start a fresh keyboard traversal.
        js('document.querySelector("a:is([href=\'#main\'],[href=\'#content\'])").focus()')
        cmd("Input.dispatchKeyEvent", type="keyDown", key="Tab", windowsVirtualKeyCode=9)
        cmd("Input.dispatchKeyEvent", type="keyUp", key="Tab", windowsVirtualKeyCode=9)
        assert js('document.activeElement !== document.body && document.activeElement !== document.querySelector("a:is([href=\'#main\'],[href=\'#content\'])")')
        assert js('getComputedStyle(document.activeElement).outlineStyle !== "none"')
        target = js('document.querySelector("a:is([href=\'#main\'],[href=\'#content\'])").hash')
        assert js('!!document.querySelector('+json.dumps(target)+')')

    cmd("Page.navigate", url="http://127.0.0.1:5293/")
    accessibility_probe()
    (lab/"citizen-home.png").write_bytes(base64.b64decode(cmd("Page.captureScreenshot",format="png")["data"]))
    click("Sign in")
    click("Create account")
    heading("Create account")
    mail = "browser@phase9.example.com"
    pw = secrets.token_urlsafe(22)
    field("[name=display_name]", "Fictional Browser Citizen")
    field("[name=email]", mail)
    field("[name=password]", pw)
    js('document.querySelector("form").requestSubmit()')
    heading("Sign in")
    field("[name=email]", mail)
    field("[name=password]", pw)
    js('document.querySelector("form").requestSubmit()')
    heading("My dashboard")
    click("Submit a grievance")
    wait(lambda: js('document.body.innerText.includes("Voice intake")'), "voice controls")
    assert js('Array.from(document.querySelectorAll("button")).find(b=>b.textContent==="Start recording").disabled')
    wait(lambda: js('document.body.innerText.includes("Use the text field below")'), "text fallback")
    if os.environ.get("SAMADHAN_TEST_WAV"):
        js('document.querySelector("fieldset input[type=checkbox]").click()')
        click("Start recording")
        wait(lambda: js('document.body.innerText.includes("Recording 1 s")'), "synthetic microphone")
        time.sleep(2)
        click("Stop")
        click("Transcribe one phrase on this computer")
        wait(lambda: js('!!document.querySelector("fieldset textarea")'),"Windows offline transcript")
        spoken=js('document.querySelector("fieldset textarea").value')
        print("Synthetic audio actual transcript:", spoken)
        click("Use reviewed transcript")
        assert js('document.querySelector("main textarea").value')==spoken
        js('document.querySelector("main textarea").select()')
    field("textarea", "Fictional pipline leaking near the test stand.")
    click("Save draft")
    click("Analyze draft")
    wait(lambda: js('!!document.querySelector("input[type=checkbox]")'), "actual preview")
    click("Review preview")
    time.sleep(0.3)
    js('Array.from(document.querySelectorAll("input[type=checkbox]")).at(-1).click()')
    click("Confirm registration")
    heading("Status history")
    wait(lambda: js('document.querySelectorAll("main section ol li").length>0'), "recorded timeline")
    reference = js('document.querySelector("main section h2").textContent')
    gid = js('location.pathname.split("/").pop()')
    staff_password = secrets.token_urlsafe(32)
    reviewer_password = secrets.token_urlsafe(32)
    fixture_env = dict(env, PYTHONPATH=os.pathsep.join([str(repo / "services/api"), str(officer / "dev")]))
    subprocess.run([python, "-c",
        "from fictional_authority import setup,enable_fictional_auditor,provision_reviewer; "
        "import sys,json; a,b=json.load(sys.stdin); setup(a); enable_fictional_auditor(); "
        "provision_reviewer('reviewer@example.org', sys.argv[1], b)",
        "D002" if len(sys.argv)==3 else "phase9-fictional"],
        input=json.dumps([staff_password,reviewer_password]), text=True, env=fixture_env,check=True)

    def select_by_text(selector, text):
        target = json.dumps(selector)
        expression = ('(()=>{const s=document.querySelector('+target+');'
                      'const o=Array.from(s?.options??[]).find(x=>x.text.includes('+json.dumps(text)+'));'
                      'if(!o)return false;s.value=o.value;s.dispatchEvent(new Event("change",{bubbles:true}));return true})()')
        wait(lambda: js(expression), "select "+text)

    if len(sys.argv)==3:
        heading("Clarify the service needed")
        select_by_text("main section select", "Pipeline leakage")
        js('Array.from(document.querySelectorAll("label")).find(e=>e.textContent.includes("Share the department")).querySelector("input").click()')
        click("Send service referral")
        wait(lambda:js('document.body.innerText.includes("Your service referral is recorded")'), "owner referral")

    cmd("Page.navigate", url="http://127.0.0.1:5294/")
    heading("Staff sign in")
    accessibility_probe()
    field("[name=email]", "officer@phase9.example.com")
    field("[name=password]", staff_password)
    click("Sign in")
    heading("Case queue")
    click("Initial review")
    click("Designate reviewer for "+reference)
    assert not js('document.body.innerText.includes("near the test stand")')
    select_by_text("main section select", "duty reviewer")
    js('document.querySelector("main input[type=checkbox]").click()')
    capture_page("sealed-review.png")
    click("Confirm designation")
    wait(lambda:js('document.body.innerText.includes("Reviewer designated")'), "sealed delegation")
    click("Sign out")
    heading("Staff sign in")
    field("[name=email]", "reviewer@example.org")
    field("[name=password]", reviewer_password)
    click("Sign in")
    heading("Case queue")
    wait(
        lambda: js('document.querySelector("tbody a")?.textContent.trim()') == reference,
        "Scoped case listed",
    )
    for name, width, height in [("desktop", 1440, 900), ("tablet", 820, 980), ("mobile", 390, 844)]:
        cmd(
            "Emulation.setDeviceMetricsOverride",
            width=width,
            height=height,
            deviceScaleFactor=1,
            mobile=False,
        )
        time.sleep(0.3)
        assert js("document.documentElement.scrollWidth<=innerWidth"), name + " overflow"
        (lab / (name + ".png")).write_bytes(
            base64.b64decode(cmd("Page.captureScreenshot", format="png")["data"])
        )
    cmd(
        "Emulation.setDeviceMetricsOverride",
        width=1440,
        height=900,
        deviceScaleFactor=1,
        mobile=False,
    )
    click(reference)
    heading("Record a human decision")
    if len(sys.argv)==3:
        wait(lambda: js('document.body.innerText.includes("Pipeline leakage")'), "consented service")

    def select_option(index, value):
        selector = 'document.querySelectorAll("main form select")[' + str(index) + "]"
        wait(lambda: js("!!" + selector), "decision select")
        js(
            "(()=>{const s="
            + selector
            + ";s.value="
            + ("s.options[1].value" if value is None else json.dumps(value))
            + ';s.dispatchEvent(new Event("change",{bubbles:true}))})()'
        )

    for ver, action in enumerate(["route", "assign", "start", "resolve"], 1):
        wait(
            lambda ver=ver: js(
                'document.body.innerText.includes("confirm this decision for version '
                + str(ver)
                + '")'
            ),
            action,
        )
        if action == "resolve":
            click("Propose simulated work order")
            click("Approve proposal")
            wait(lambda: js('document.body.innerText.includes("succeeded")'), "simulated order")
            click("Simulate delivery")
            wait(lambda: js('Array.from(document.querySelectorAll("main p")).some(e=>e.textContent.trim().endsWith("simulated"))'), "simulated delivery")
        select_option(0, action)
        if action == "route" and len(sys.argv)==3:
            select_by_text("main form label:nth-of-type(2) select", "Pipeline leakage")
        elif action in ("route", "assign"):
            select_option(1, None)
        field("main form textarea", "Fictional " + action + " decision")
        js('document.querySelector("main form input[type=checkbox]").click()')
        click("Record decision")
    wait(lambda: js('document.querySelector(".badge")?.textContent') == "resolved", "resolution")
    cmd("Page.navigate", url="http://127.0.0.1:5293/track/" + gid)
    heading("Sign in")
    field("[name=email]", mail)
    field("[name=password]", pw)
    js('document.querySelector("form").requestSubmit()')
    heading("Status history")
    wait(lambda: js('!!document.querySelector("main form select")'), "citizen resolution decision")
    select_option(0, "accept")
    field("main form textarea", "Fictional citizen verification")
    js('document.querySelector("main form input[type=checkbox]").click()')
    click("Submit decision")
    wait(
        lambda: js('document.querySelector("main .gov-pill")?.textContent') == "Closed",
        "citizen acceptance",
    )
    if len(sys.argv)==3:
        wait(lambda: js('document.body.innerText.includes("Water Supply Department") && document.body.innerText.includes("3 days")'), "owner department and service target")
        assert js('document.body.innerText.includes("Officer assigned")')
        js('Array.from(document.querySelectorAll("h2")).find(e=>e.textContent==="Case progress").scrollIntoView({block:"start"})')
        capture_page("citizen-progress.png")
        print("PASS citizen service referral, sealed coordinator designation, D002/C003 routing, assignment, investigation, resolution, citizen acceptance and 3-day catalog target")
    # The citizen journey above retains its unknown policy snapshots. Exercise a
    # second, explicitly ordinary synthetic case through the existing graph API.
    trace_gid = subprocess.check_output(
        [python, "-c", "from fictional_authority import seed_trace_smoke_case; print(seed_trace_smoke_case())"],
        env=fixture_env, text=True,
    ).strip()

    def local_post(path, body, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        req = urllib.request.Request("http://127.0.0.1:8290/api/v1/" + path,
                                     data=json.dumps(body).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=15) as response:
            return json.load(response), response.headers["X-Correlation-ID"]

    staff_token, _ = local_post("auth/login", {"email": "officer@phase9.example.com", "password": staff_password})
    trace_run, correlation = local_post("workflows", {"kind":"grievance", "resource":trace_gid},
                                        staff_token["access_token"])
    cmd("Page.navigate", url="http://127.0.0.1:5294/")
    heading("Staff sign in")
    field("[name=email]", "officer@phase9.example.com")
    field("[name=password]", staff_password)
    click("Sign in")
    click("Workflow monitor")
    click("Inspect execution")
    wait(lambda:js('document.body.innerText.includes("No interruption") || document.body.innerText.includes("Node filter")'), "run inspection")
    capture_page("workflow-monitor.png")
    click("Department analytics")
    heading("Status distribution")
    click("Administration")
    heading("Directory and access")
    if len(sys.argv)==3:
        select_by_text("main section select", "categories")
        wait(lambda: js('document.querySelector("tbody")?.innerText.includes("Pipeline leakage")'), "catalog rows")
        assert js('document.querySelector("tbody").innerText.includes("C003")')
        assert js('document.querySelector("tbody").innerText.includes("D002")')
    click("Case queue")
    click("PHASE11-TRACE-FIXTURE")
    heading("Local case timeline")
    wait(lambda: js('document.querySelector(".case-trace")?.innerText.includes('
                    + json.dumps(trace_run["run"]) + ')'), "real graph run")
    selector = 'input[aria-invalid]'
    field(selector, correlation)
    click("Filter")
    wait(lambda: js('document.querySelector(".case-trace")?.innerText.includes("current_scope")'),
         "scoped privacy event")
    js('document.querySelector(".case-trace").scrollIntoView({block:"center"})')
    (lab / "agent-trace.png").write_bytes(
        base64.b64decode(cmd("Page.captureScreenshot", format="png")["data"])
    )
    js('document.querySelector("input[aria-invalid]").select()')
    field(selector, "00000000-0000-4000-8000-000000000001")
    click("Filter")
    wait(lambda: js('document.body.innerText.includes("No recorded events")'), "unmatched correlation")
    def capture_section(selector, filename):
        js(selector + '.scrollIntoView({block:"center"})')
        time.sleep(.35)
        (lab / filename).write_bytes(base64.b64decode(cmd("Page.captureScreenshot", format="png")["data"]))

    click("Case automation audit")
    wait(lambda: js('document.body.innerText.includes("AI_SYSTEM · advisory.infer")'),"real model audit")
    capture_section('Array.from(document.querySelectorAll("article strong")).find(e=>e.textContent.includes("AI_SYSTEM"))',
                    "automation-audit.png")
    heading("Agent cockpit (policy · inference · SLA)")
    wait(lambda: js('document.body.innerText.includes("Sentiment: negative")'), "actual local inference")
    capture_section('Array.from(document.querySelectorAll("h2")).find(e=>e.textContent==="Agent cockpit (policy · inference · SLA)").parentElement',
                    "officer-inference.png")
    cmd("Page.navigate", url="http://127.0.0.1:5293/track/" + trace_gid)
    heading("Sign in")
    field("[name=email]", mail)
    field("[name=password]", pw)
    js('document.querySelector("form").requestSubmit()')
    heading("Status history")
    click("Prepare receipt request")
    click("Start guided session")
    wait(lambda: js("!!(" + find("Check again") + ")"), "active guided receipt session")
    click("Review preview")
    wait(lambda: js('!!document.querySelector("main input[type=checkbox]")'), "receipt confirmation")
    js('Array.from(document.querySelectorAll("main input[type=checkbox]")).at(-1).click()')
    click("Confirm registration")
    heading("Status history")
    wait(lambda: js('document.body.innerText.includes("Replacement tracking receipt for original grievance PHASE11-TRACE-FIXTURE")'),
         "owner-visible digital receipt")
    assert js('document.querySelector("main .gov-pill").textContent') == "Resolved"
    assert not js('document.body.innerText.includes("Prepare receipt request")')
    capture_section('Array.from(document.querySelectorAll("strong")).find(e=>e.textContent==="Automated resolution").parentElement',
                    "automatic-receipt.png")
    select_option(0, "dispute")
    field("main form textarea", "Fictional request for another review")
    js('document.querySelector("main form input[type=checkbox]").click()')
    click("Submit decision")
    wait(lambda: js('document.querySelector("main .gov-pill")?.textContent') == "Reopened", "disputed receipt")
    print("PASS local summary, negative sentiment, uncalibrated confidence, automatic receipt and citizen dispute")
    print(
        "PASS fictional citizen lifecycle, three responsive captures, separate seeded case with real graph events and correlation filtering"
    )
    if len(sys.argv) == 3:
        (tmp / ".browser-scenario").touch()
        fixture = json.loads(subprocess.check_output([python,str(officer/"dev/judging_scenarios.py"),
                             trace_gid], env=fixture_env,text=True))

        def visit_citizen(path):
            cmd("Page.navigate",url="http://127.0.0.1:5293"+path)
            heading("Sign in")
            field("[name=email]",mail)
            field("[name=password]",pw)
            js('document.querySelector("form").requestSubmit()')

        def select_value(selector,value):
            wait(lambda: js("!!document.querySelector("+json.dumps(selector)+")"),selector)
            js("(()=>{const el=document.querySelector("+json.dumps(selector)+");el.value="+json.dumps(value)
               +";el.dispatchEvent(new Event('change',{bubbles:true}));})()")

        visit_citizen("/track/"+trace_gid)
        heading("Report incorrect routing")
        select_value("main section select",fixture["target_department"])
        click("Preview routing complaint")
        click("Review preview")
        wait(lambda: js('!!document.querySelector("main input[type=checkbox]")'),"routing confirmation")
        js('Array.from(document.querySelectorAll("main input[type=checkbox]")).at(-1).click()')
        click("Confirm registration")
        heading("Status history")
        wait(lambda: js('document.querySelector("main .gov-pill")?.textContent')=="Awaiting human review",
             "routing complaint awaiting actual transfer")
        child_path = js("location.pathname")
        cmd("Page.navigate",url="http://127.0.0.1:5294/")
        heading("Staff sign in")
        field("[name=email]","officer@phase9.example.com")
        field("[name=password]",staff_password)
        click("Sign in")
        heading("Case queue")
        select_value("select.scope, .scope select",fixture["origin"])
        click("PHASE11-TRACE-FIXTURE")
        heading("Record a human decision")
        select_option(0,"transfer")
        select_option(1,fixture["target_category"])
        field("main form textarea","Simulated reviewer verified the lighting department.")
        js('document.querySelector("main form input[type=checkbox]").click()')
        click("Record decision")
        wait(lambda: js('!document.querySelector("main form textarea")'),"transfer completed")

        visit_citizen(child_path)
        heading("Status history")
        wait(lambda: js('document.body.innerText.includes("Verified transfer of PHASE11-TRACE-FIXTURE")'),
             "C028 transfer evidence")
        assert js('document.querySelector("main .gov-pill").textContent')=="Resolved"
        capture_section('Array.from(document.querySelectorAll("strong")).find(e=>e.textContent==="Automated resolution").parentElement',
                        "organizer-routing.png")
        select_option(0,"accept")
        js('document.querySelector("main form input[type=checkbox]").click()')
        click("Submit decision")
        wait(lambda: js('document.querySelector("main .gov-pill")?.textContent')=="Closed","C028 accepted")

        visit_citizen("/intake")
        field("textarea","Fictional harassment report for protected review.")
        click("Save draft")
        click("Analyze draft")
        click("Start guided session")
        wait(lambda: js('document.body.innerText.includes("Sensitive-case review")'),"C017 review gate")
        capture_section('document.querySelector("main")',"sensitive-review.png")
        click("Sign out")
        heading("Sign in")

        cmd("Page.navigate",url="http://127.0.0.1:5294/")
        heading("Staff sign in")
        field("[name=email]","officer@phase9.example.com")
        field("[name=password]",staff_password)
        click("Sign in")
        heading("Case queue")
        select_value(".scope select",fixture["target_department"])
        click("DEMO-PARK-1")
        def inspect_item(tab,label,value,action,need,filename):
            click(tab)
            selector='Array.from(document.querySelectorAll("label")).find(e=>e.textContent.includes('+json.dumps(label)+')).querySelector("input")'
            wait(lambda: js("!!("+selector+")"),label)
            js(selector+'.focus()')
            cmd("Input.insertText",text=value)
            click(action)
            wait(lambda: all(js('document.body.innerText.toLowerCase().includes('+json.dumps(n.lower())+')')
                             for n in need),filename)
            capture_section(selector,filename+".png")
        click("Duplicate review")
        click("Find reviewed groups for this case")
        click("View group of 3 cases")
        wait(lambda: all(js('document.body.innerText.includes('+json.dumps(i)+')') for i in fixture["ids"]),
             "authorized three-member roster")
        capture_section('document.querySelector("main fieldset ul")',"duplicate-group.png")
        inspect_item("SLA and escalation","Existing proposal ID",fixture["proposal"],"Inspect proposal",
                     ["actual breach",fixture["proposal"]],"escalation-review")
        click("Department analytics")
        heading("Status distribution")
        def metric(label):
            return js('Array.from(document.querySelectorAll(".metric-grid section")).find(el=>el.querySelector("h2").textContent==='+json.dumps(label)+')?.querySelector("strong").textContent')
        wait(lambda: metric("Reviewed duplicate groups") == "1", "one fully authorized duplicate group")
        assert metric("Active breach alerts") == "1"
        capture_page("department-analytics.png")
        accessibility_probe()
        print("PASS department analytics displayed 1 verified group and 1 active breach alert")
        click("Sign out")
        heading("Staff sign in")
        print("PASS C028 actual transfer and citizen acceptance, C017 sensitive gate, three-member group, SLA escalation, officer logout")
except Exception:
    if "js" in globals():
        print(
            "Screen headings/errors:",
            js('Array.from(document.querySelectorAll("h1,h2,[role=alert]")).map(e=>e.textContent)'),
        )
    print("Diagnostics directory:", tmp)
    raise
finally:
    if "socket" in globals():
        try:
            socket.send(json.dumps(dict(id=99999, method="Browser.close")))
        except OSError:
            pass
        socket.close()
    for proc in reversed(procs):
        if proc.poll() is None:
            proc.terminate()
