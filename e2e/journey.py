"""Chromium + production Vite build + real API with loopback fixture provider."""

import json
import os
import shutil
import subprocess
import sys
import time
from functools import partial
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
COLLEGE = json.loads((ROOT / "backend/tests/integration/college.json").read_text())
WEB = "http://127.0.0.1:4174"
QR = "Yes, include QR-based attendance tracking in the initial release."
HOST = "We will provide and manage the hosting account on AWS."
SCENARIOS = [COLLEGE]
SCENARIOS.append(json.loads((ROOT / 'backend/tests/requirements/fixtures/hotel-provider.json').read_text()))
SCENARIOS.append(SCENARIOS[-1])  # Exercise the hotel fixture at both viewport sizes.
for name in (
    "analysis-result",
    "analysis-complete",
    "analysis-conflicting-pages",
    "analysis-exclusions",
):
    SCENARIOS.append(json.loads((ROOT / f"contracts/fixtures/{name}.json").read_text()))
for padding in [0, 9975]:
    text = "Build a mobile app."
    SCENARIOS.append(
        {
            "original_request": " " * padding + text,
            "requirements": {
                "confirmed": [
                    {
                        "text": text,
                        "evidence": text,
                        "category": "scope",
                        "kind": "deliverable",
                        "reason": "Explicit.",
                    }
                ],
                "unclear": [],
                "missing": [],
            },
        }
    )
calls = []


class Provider(BaseHTTPRequestHandler):
    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        content = data["messages"][1]["content"]
        fixture = next(
            s for s in SCENARIOS if json.dumps(s["original_request"], ensure_ascii=False) in content
        )
        calls.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(
            json.dumps(
                {"choices": [{"message": {"content": json.dumps(fixture["requirements"])}}]}
            ).encode()
        )


def capture(page, name):
    if os.environ.get("CAPTURES"):
        page.screenshot(path=f"{os.environ['CAPTURES']}/{name}.png")


def journey(browser, width):
    page = browser.new_page(
        viewport={"width": width, "height": 850},
        permissions=["clipboard-read", "clipboard-write"],
        reduced_motion="reduce",
    )
    page.set_default_timeout(15000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(WEB)
    page.get_by_text("College events", exact=True).wait_for()
    capture(page, f"intake-{width}")
    page.get_by_text("College events", exact=True).click()
    assert page.locator("#request-text").input_value() == COLLEGE["original_request"]
    page.get_by_text("Analyze request", exact=True).click()
    page.get_by_text("Project readiness", exact=True).wait_for()
    assert "68" in page.locator("summary").inner_text()
    page.locator("#trace-REQ-009").click()
    assert page.locator("mark").text_content() == COLLEGE["requirements"]["unclear"][0]["evidence"]
    assert page.locator("pre").text_content() == COLLEGE["original_request"]
    capture(page, f"trace-{width}")
    page.locator("mark").click()
    assert page.locator("#trace-REQ-009").evaluate("(e) => document.activeElement === e")
    page.locator("#trace-REQ-010").click()
    assert page.locator("mark").count() == 0
    page.locator("summary").click()
    page.locator("#workspace-heading").evaluate("e => e.scrollIntoView()")
    capture(page, f"risks-{width}")
    page.get_by_role("button", name="Should we include", exact=False).click()
    page.wait_for_function("document.activeElement.id === 'answer-Q-001'")
    page.locator("#answer-Q-001").fill(QR)
    capture(page, f"answers-{width}")
    page.get_by_text("Regenerate brief", exact=True).click()
    page.get_by_text("Readiness 68 → 81", exact=False).wait_for()
    page.get_by_role("tab", name="Clarifications").click()
    assert page.locator("#answer-Q-001").input_value() == QR
    page.locator("#answer-Q-002").fill(HOST)
    page.get_by_text("Regenerate brief", exact=True).click()
    page.get_by_text("Readiness 81 → 100", exact=False).wait_for()
    assert page.locator("pre").text_content() == COLLEGE["original_request"]
    assert "exclusion" in page.locator("main").text_content().lower()
    for tab in ("Project brief", "Deliverables", "Clarifications", "Requirement analysis"):
        page.get_by_role("tab", name=tab).click()
        if tab in ("Project brief", "Deliverables"):
            assert page.locator("textarea, input").evaluate_all(
                "els => els.some(e => e.value.includes('include QR-based'))"
            )
        assert page.evaluate("document.body.scrollWidth <= window.innerWidth"), (width, tab)
    page.get_by_role("button", name="Copy complete review").click()
    page.get_by_text("Copied", exact=True).wait_for()
    output = page.evaluate("navigator.clipboard.readText()")
    for phrase in [
        QR,
        HOST,
        # Chromium returns native clipboard newlines (CRLF on Windows).
        # Keep the comparison exact, including every paragraph separator.
        COLLEGE["original_request"].replace("\n", os.linesep),
        "100/100",
        "REQ-009",
        "[resolved]",
        "Do not include online payments",
    ]:
        assert phrase in output
    assert not errors, errors
    page.close()
    print(f"Passed college journey at {width}px", flush=True)


def run():
    with sync_playwright() as pw:
        executable = (
            shutil.which("google-chrome")
            if os.getenv("GITHUB_ACTIONS")
            else shutil.which("chromium")
        )
        browser = pw.chromium.launch(executable_path=executable)
        for width in [1366, 390]:
            journey(browser, width)
        for index, scenario in enumerate(SCENARIOS[1:]):
            page = browser.new_page(viewport={'width': 390 if index == 0 else 1366, 'height': 850})
            page.goto(WEB)
            page.locator("#request-text").fill(scenario["original_request"])
            page.get_by_text("Analyze request", exact=True).click()
            page.locator("#trace-REQ-001").click(timeout=10000)
            assert page.locator("pre").text_content() == scenario["original_request"]
            assert (
                page.locator("mark").text_content()
                == scenario["requirements"]["confirmed"][0]["evidence"]
            )
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            if "5 pages" in scenario["original_request"]:
                assert "1 critical blocker" in page.locator("summary").inner_text()
            page.close()
        browser.close()
    assert len(calls) == len(SCENARIOS) + 1, calls
    print(f"Passed {len(SCENARIOS) - 1} additional browser scenarios. No model calls for regeneration.")


if __name__ == "__main__":
    servers = [
        ThreadingHTTPServer(("127.0.0.1", 8113), Provider),
        ThreadingHTTPServer(
            ("127.0.0.1", 4174),
            partial(SimpleHTTPRequestHandler, directory=str(ROOT / "frontend/dist")),
        ),
    ]
    for server in servers:
        Thread(target=server.serve_forever, daemon=True).start()
    child = subprocess.Popen(
        [
            os.getenv("BACKEND_PYTHON", sys.executable),
            "-m",
            "uvicorn",
            "app.main:app",
            "--port",
            "8112",
            "--no-access-log",
        ],
        cwd=ROOT / "backend",
        env={
            **os.environ,
            "LLM_BASE_URL": "http://127.0.0.1:8113/v1",
            "LLM_MODEL": "test",
            "LLM_API_KEY": "fixture-only",
            "NO_PROXY": "127.0.0.1",
            "CORS_ORIGINS": WEB,
        },
    )
    try:
        for _ in range(100):
            try:
                with urlopen("http://127.0.0.1:8112/ready", timeout=1):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Local API did not start")
        run()
    finally:
        child.terminate()
        child.wait()
        for server in servers:
            server.shutdown()
            server.server_close()
