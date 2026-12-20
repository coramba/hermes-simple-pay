import functools
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from websockets.sync.client import connect

from simple_pay.cdp.client import Page

FIXTURES = Path(__file__).parent / "fixtures"
CHROME = os.environ.get("CHROME") or next(
    filter(None, map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"))), "")


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def _serve(host):
    server = ThreadingHTTPServer((host, 0), functools.partial(_Quiet, directory=FIXTURES))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _wait_for(cond, timeout=10.0):
    deadline = time.monotonic() + timeout
    while not (result := cond()):
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.1)
    return result


@pytest.fixture
def wait_for():
    return _wait_for


@pytest.fixture(scope="session")
def origins():
    """Two different sites: 127.0.0.1 and localhost, on separate ports (so iframes become OOPIFs)."""
    a, b = _serve("127.0.0.1"), _serve("127.0.0.1")
    yield f"http://127.0.0.1:{a.server_port}", f"http://localhost:{b.server_port}"
    a.shutdown()
    b.shutdown()


@pytest.fixture(scope="session")
def browser_ws():
    if not os.path.exists(CHROME):
        pytest.skip("Chrome not found")
    with tempfile.TemporaryDirectory() as profile:
        # GitHub's Ubuntu runners block Chrome's sandbox (no unprivileged user namespaces): off there only.
        sandbox = ["--no-sandbox"] if os.environ.get("CI") else []
        proc = subprocess.Popen(
            [CHROME, "--headless=new", "--site-per-process", "--remote-debugging-port=0", f"--user-data-dir={profile}",
             "--no-first-run", "--no-default-browser-check", "--window-size=1000,800", *sandbox, "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = Path(profile) / "DevToolsActivePort"
        port, path = _wait_for(lambda: port_file.exists() and len(lines := port_file.read_text().split()) >= 2 and lines[:2])
        yield f"ws://127.0.0.1:{port}{path}"
        proc.terminate()
        proc.wait(10)


@pytest.fixture
def open_page(browser_ws):
    """open_page(url, frames=0) -> attached Page after load with `frames` OOPIF sessions."""
    pages = []

    def _open(url, frames=0):
        with connect(browser_ws) as ws:
            ws.send(json.dumps({"id": 1, "method": "Target.createTarget", "params": {"url": url}}))
            target_id = json.loads(ws.recv())["result"]["targetId"]
        page = Page.connect(browser_ws, target_id)
        pages.append((page, target_id))
        _wait_for(lambda: page.evaluate(page.session, "location.protocol + document.readyState") == "http:complete")
        _wait_for(lambda: len(page.frames()) == frames + 1)
        return page

    yield _open
    for page, target_id in pages:
        page.send("Target.closeTarget", {"targetId": target_id})
        page.close()
