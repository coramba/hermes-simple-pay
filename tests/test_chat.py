from types import SimpleNamespace

import pytest

from simple_pay import cards, chat, ledger, security, store, tools


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setattr(security, "problems", lambda cfg=None: [])
    monkeypatch.setattr(security, "warnings", lambda: ["security.warn_browser_exec"])
    monkeypatch.setattr(security, "plugin_settings", lambda: {})
    monkeypatch.setattr(tools, "_getter", None)
    monkeypatch.setattr(chat, "loaded_policy", "relaxed")


def add_card():
    store.save([cards.Card(alias="personal", holder="Ann", pan="4242424242424242", exp_month=12, exp_year=2099,
                           cvc="123", default=True)])


def test_status_without_cards():
    out = chat.handle("")
    assert out.startswith("💳 simple-pay 0.") and "Agent policy: relaxed" in out and "Language: en" in out
    assert "No cards stored" in out and "Last payment" not in out and "🟢 Payments are allowed." in out
    assert "⚠️ Warnings: 1, see /simplepay doctor" in out


def test_status_with_card_and_payment():
    add_card()
    ledger.record("https://shop.test", "9.99", "EUR", "VISA •••• 4242", "succeeded")
    out = chat.handle("status", platform="telegram")
    assert 'Cards: 1 · default VISA •••• 4242 ("personal")' in out
    assert f"{chat.SEP}\nLast payment:\n✅ " in out and "· `shop.test` · 9.99 EUR · VISA •••• 4242" in out
    assert "https://" not in out
    assert "· shop.test ·" in chat.handle("history", platform="desktop")
    assert "4242424242424242" not in out and "123" not in out.replace("2099", "")


def test_policy_pending_after_settings_change(monkeypatch):
    monkeypatch.setattr(tools, "_getter", lambda k, v: "strict" if k == "agent_policy" else v)
    assert "Agent policy: relaxed (settings say strict" in chat.handle("")


def test_cards_history_usage_and_private_only():
    add_card()
    assert chat.handle("cards").split("\n")[2:] == ["⭐ personal", "    VISA •••• 4242 · 12/99 · no limits"]
    assert chat.handle("history") == "No payments yet."
    assert chat.handle("doctor").split("\n")[2:] == ["🟢 Payments are allowed.", chat.SEP, "⚠️ Warnings:",
                                                    "• browser_exec runs Python on this host, so a compromised "
                                                    "agent could still read the store through it."]
    assert chat.handle("nope").startswith("/simplepay: status") and chat.handle("help") == chat.handle("nope")
    assert chat.handle("cards", source=SimpleNamespace(chat_type="group")) == "Use /simplepay in a private chat."
    assert "personal" in chat.handle("cards", source=SimpleNamespace(chat_type="dm"))


def test_refused_and_insecure(monkeypatch):
    monkeypatch.setattr(security, "problems", lambda cfg=None: ["security.backend_local"])
    out = chat.handle("")
    assert "🔴 Payments are refused" in out and "✗ Terminal backend is local" in out
    monkeypatch.setattr(security, "plugin_settings", lambda: {"allow_insecure": True})
    assert "🟡 Payments are allowed despite setup problems" in chat.handle("")
