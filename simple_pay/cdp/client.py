"""Own CDP websocket to the agent's tab, with OOPIF child sessions via auto-attach.

Never log the cdp_url (it may carry a token); exception messages never carry page values.
"""
import json
import random

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect


class CdpError(Exception):
    pass


class BrowserNotReady(CdpError):
    pass


class FieldsNotFound(CdpError):
    def __init__(self, missing, frames=()):
        self.missing = list(missing)
        self.frames = list(frames)  # origins of the frames searched (diagnostics; no page content)
        super().__init__("card fields not found: " + ", ".join(self.missing))


class FillError(CdpError):
    def __init__(self, kind):
        self.kind = kind
        super().__init__(f"could not fill the {kind} field")


class Page:
    def __init__(self, ws):
        self._ws = ws
        self._id = 0
        self._pending = set()  # ids of fire-and-forget commands
        self.session = None  # top page session
        self.parents = {}  # OOPIF session -> parent session
        self.pointer = (random.uniform(50, 400), random.uniform(50, 300))

    @classmethod
    def connect(cls, cdp_url, target_id):
        try:
            ws = connect(cdp_url, max_size=2**26, open_timeout=10)
        except Exception:
            raise BrowserNotReady("cannot connect to the browser") from None
        page = cls(ws)
        try:
            page.session = page.send("Target.attachToTarget", {"targetId": target_id, "flatten": True})["sessionId"]
            page._auto_attach(page.session)
            page._drain()
        except CdpError:
            page.close()
            raise BrowserNotReady("cannot attach to the browser tab") from None
        return page

    @classmethod
    def for_task(cls, task_id):
        try:
            from browser.supervisor import SUPERVISOR_REGISTRY

            key = task_id or "default"
            cdp_url = SUPERVISOR_REGISTRY.capture(key).cdp_url
            target_id = getattr(SUPERVISOR_REGISTRY.get(key), "_driven_target_id", None)
        except Exception:
            target_id = None
        if not target_id:
            raise BrowserNotReady("no browser tab for this task; open the checkout page with browser_exec first")
        return cls.connect(cdp_url, target_id)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self._ws.close()

    def send(self, method, params=None, session=None):
        mid = self._post(method, params, session)
        while True:
            msg = self._recv()
            if msg.get("id") == mid:
                if "error" in msg:
                    raise CdpError(f"{method} failed: {msg['error'].get('message')}")
                return msg.get("result", {})

    def evaluate(self, session, expr):
        r = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True}, session)
        if "exceptionDetails" in r:
            raise CdpError("page script failed")
        return r["result"].get("value")

    def frames(self):
        """Top session first, then every attached OOPIF session."""
        self._drain()
        return [self.session, *self.parents]

    @property
    def origin(self):
        return self.evaluate(self.session, "location.origin")

    def _post(self, method, params, session):
        self._id += 1
        msg = {"id": self._id, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        self._ws.send(json.dumps(msg))
        return self._id

    def _auto_attach(self, session):
        params = {"autoAttach": True, "waitForDebuggerOnStart": False, "flatten": True}
        self._pending.add(self._post("Target.setAutoAttach", params, session))

    def _drain(self):
        while self._pending:
            self._recv()

    def _recv(self):
        try:
            msg = json.loads(self._ws.recv(timeout=30))
        except (ConnectionClosed, TimeoutError):
            raise CdpError("browser connection lost") from None
        method, params = msg.get("method"), msg.get("params", {})
        if method == "Target.attachedToTarget" and params["targetInfo"]["type"] == "iframe":
            self.parents[params["sessionId"]] = msg.get("sessionId")
            self._auto_attach(params["sessionId"])
        elif method == "Target.detachedFromTarget":
            self.parents.pop(params.get("sessionId"), None)
        self._pending.discard(msg.get("id"))
        return msg
