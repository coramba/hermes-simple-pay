import stat

from simple_pay import ledger, paths


def test_history_and_last_wins():
    a = ledger.record("https://shop.test", "10.50", "eur", "VISA •••• 4242", "awaiting_3ds")
    b = ledger.record("https://other.test", 5, "USD", "VISA •••• 4242", "failed")
    ledger.update(a["id"], "succeeded")
    h = ledger.history()
    assert [e["id"] for e in h] == [b["id"], a["id"]]
    assert ledger.get(a["id"])["status"] == "succeeded"
    assert ledger.get(a["id"])["currency"] == "EUR"
    assert ledger.history(1) == [ledger.get(b["id"])]
    assert stat.S_IMODE(paths.file(paths.LEDGER).stat().st_mode) == 0o600


def test_find_duplicate_window():
    e = ledger.record("https://shop.test", "10.5", "EUR", "VISA •••• 4242", "succeeded")
    now = e["ts"]
    assert ledger.find_duplicate("https://shop.test", "10.50", "eur", 600, now=now + 10)["id"] == e["id"]
    assert ledger.find_duplicate("https://shop.test", "10.50", "EUR", 600, now=now + 601) is None
    assert ledger.find_duplicate("https://shop.test", "11", "EUR", 600, now=now) is None
    assert ledger.find_duplicate("https://evil.test", "10.5", "EUR", 600, now=now) is None
    ledger.update(e["id"], "failed")
    assert ledger.find_duplicate("https://shop.test", "10.5", "EUR", 600) is None
