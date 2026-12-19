"""Masked payment log: one JSON line per event in payments.jsonl; a later line with the same id wins."""

import json
import os
import secrets
import time
from decimal import Decimal

from . import paths

ACTIVE = ("succeeded", "unknown", "awaiting_3ds")


def _append(entry: dict) -> dict:
    fd = os.open(paths.file(paths.LEDGER), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def record(origin: str, amount, currency: str, card: str, status: str, id: str | None = None) -> dict:
    """`card` is the masked label (e.g. 'VISA •••• 4242'), never the PAN."""
    return _append({
        "id": id or "pay_" + secrets.token_hex(6), "origin": origin, "amount": str(Decimal(str(amount))),
        "currency": currency.upper(), "card": card, "status": status, "ts": time.time(),
    })


def update(id: str, status: str) -> dict:
    return _append({**get(id), "status": status, "ts": time.time()})


def _latest() -> dict[str, dict]:
    f = paths.file(paths.LEDGER)
    out: dict[str, dict] = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                out[e["id"]] = e
    return out


def history(n: int | None = None) -> list[dict]:
    """Latest state of each payment, newest first."""
    entries = list(reversed(_latest().values()))
    return entries[:n] if n else entries


def get(id: str) -> dict | None:
    return _latest().get(id)


def find_duplicate(origin: str, amount, currency: str, window_s: float, now: float | None = None) -> dict | None:
    now = time.time() if now is None else now
    amount, currency = Decimal(str(amount)), currency.upper()
    for e in history():
        if (e["origin"] == origin and e["currency"] == currency and Decimal(e["amount"]) == amount
                and e["status"] in ACTIVE and now - e["ts"] <= window_s):
            return e
    return None
