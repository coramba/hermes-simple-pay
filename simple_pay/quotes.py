"""In-memory single-use payment quotes (new -> pending -> approved -> consumed) and the browser lock."""

import secrets
import time
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class Quote:
    origin: str
    amount: Decimal  # what is charged: the page amount when read, else the agent's
    agent_amount: str  # the agent's "amount currency", for the mismatch warning
    currency: str
    merchant: str
    description: str
    card_id: str
    card_label: str
    signature: tuple
    field_hints: dict
    submit_hint: str | None
    lang: str
    expires: float
    flags: set = field(default_factory=set)  # amount_mismatch | amount_unverified | forced_duplicate
    state: str = "new"
    tool_call_id: str | None = None
    id: str = field(default_factory=lambda: "q_" + secrets.token_hex(8))


_quotes: dict[str, Quote] = {}
_lock_until = 0.0
_cleanup = None  # clears card fields left on the page when the lock ends


def new(ttl_s: float, **kw) -> Quote:
    q = Quote(expires=time.time() + ttl_s, **kw)
    _quotes[q.id] = q
    return q


def error_key(id) -> str | None:
    """None for a live quote, else the i18n key saying why it is not."""
    q = _quotes.get(id)
    if q is None:
        return "error.quote_unknown"
    if q.state == "consumed":
        return "error.quote_used"
    return "error.quote_expired" if time.time() > q.expires else None


def get_live(id) -> Quote | None:
    return None if error_key(id) else _quotes[id]


def mark_pending(id, tool_call_id=None) -> None:
    if q := get_live(id):
        q.state, q.tool_call_id = "pending", tool_call_id


def approve(id) -> None:
    if (q := get_live(id)) and q.state == "pending":
        q.state = "approved"


def consume(id) -> Quote | None:
    """Any pay attempt uses the quote up; returns it only when a human approved it."""
    q = get_live(id)
    if q is None:
        return None
    approved, q.state = q.state == "approved", "consumed"
    return q if approved else None


def lock(seconds: float, cleanup=None) -> None:
    global _lock_until, _cleanup
    _lock_until, _cleanup = time.monotonic() + seconds, cleanup


def unlock(clear: bool = False) -> None:
    global _lock_until, _cleanup
    cleanup, _lock_until, _cleanup = _cleanup, 0.0, None
    if clear and cleanup:
        cleanup()


def locked() -> bool:
    if time.monotonic() < _lock_until:
        return True
    unlock(clear=True)  # expired: clear left-over card fields once
    return False
