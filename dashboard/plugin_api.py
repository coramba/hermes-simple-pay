"""Backend of the simple-pay settings page (desktop/plugin.js): routes under /api/plugins/simple-pay/.

Hermes imports this file on its own, so the plugin package is loaded here under a private name. Plain `def`
routes: the store is sync file I/O and runs in a worker thread, inside the request's profile scope.
Responses carry masked card data only; the card number and CVC are accepted on add and never returned.
"""

import importlib.util
import sys
from pathlib import Path

from fastapi import APIRouter

_PKG = "hermes_simple_pay_web"
_DIR = Path(__file__).resolve().parent.parent / "simple_pay"


def _load():
    for name in [m for m in sys.modules if m == _PKG or m.startswith(_PKG + ".")]:
        del sys.modules[name]  # a remount after an update must not keep the old code
    spec = importlib.util.spec_from_file_location(_PKG, _DIR / "__init__.py", submodule_search_locations=[str(_DIR)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[_PKG] = module
    spec.loader.exec_module(module)
    return importlib.import_module(_PKG + ".web")


web = _load()
router = APIRouter()


@router.get("/strings")
def strings():
    return web.strings()


@router.get("/status")
def status():
    return web.status()


@router.get("/cards")
def card_list():
    return web.card_list()


def _expected(body: dict) -> str:
    """The agent the page showed when the user acted; required for every change."""
    return str(body.get("agent") or "")


@router.post("/cards")
def card_add(body: dict):
    return web.card_add(body, expected=_expected(body))


@router.post("/cards/default")
def card_default(body: dict):
    return web.card_default(str(body.get("alias") or ""), expected=_expected(body))


@router.post("/cards/limits")
def card_limits(body: dict):
    return web.card_limits(str(body.get("alias") or ""), str(body.get("limits") or ""), expected=_expected(body))


@router.post("/cards/remove")
def card_remove(body: dict):
    return web.card_remove(str(body.get("alias") or ""), expected=_expected(body))


@router.get("/history")
def history(n: int = 20):
    return web.history(n)
