import time
from decimal import Decimal

from simple_pay import quotes


def make(ttl=600):
    return quotes.new(ttl, origin="https://shop.test", amount=Decimal("10"), agent_amount="10 EUR",
                      currency="EUR", merchant="Shop", description="x", card_id="card_1", card_label="VISA •••• 4242",
                      signature=(), field_hints={}, submit_hint=None, lang="en")


def test_lifecycle_single_use():
    q = make()
    assert quotes.get_live(q.id) is q and q.state == "new"
    quotes.approve(q.id)
    assert q.state == "new"  # approval needs a pending prompt first
    quotes.mark_pending(q.id, "c1")
    quotes.approve(q.id)
    assert q.state == "approved"
    assert quotes.consume(q.id) is q
    assert quotes.consume(q.id) is None
    assert quotes.get_live(q.id) is None and quotes.error_key(q.id) == "error.quote_used"


def test_unapproved_consume_uses_quote_up():
    q = make()
    quotes.mark_pending(q.id, "c1")
    assert quotes.consume(q.id) is None
    assert quotes.error_key(q.id) == "error.quote_used"


def test_ttl_and_unknown():
    q = make(ttl=-1)
    assert quotes.get_live(q.id) is None and quotes.error_key(q.id) == "error.quote_expired"
    assert quotes.error_key("q_nope") == "error.quote_unknown"


def test_lock_expiry():
    quotes.lock(0.05)
    assert quotes.locked()
    time.sleep(0.06)
    assert not quotes.locked()
    quotes.lock(10)
    quotes.unlock()
    assert not quotes.locked()


def test_lock_expiry_runs_cleanup_once():
    calls = []
    quotes.lock(0.05, lambda: calls.append(1))
    time.sleep(0.06)
    assert not quotes.locked() and not quotes.locked()
    assert calls == [1]
    quotes.lock(10, lambda: calls.append(2))
    quotes.unlock()
    assert calls == [1]
