import json

import pytest

from simple_pay import hooks, ledger, quotes, security, store, tools
from simple_pay.cards import Card
from simple_pay.cdp.client import Page
from simple_pay.cdp.detect import call_on, find_fields

CFG = {"typing_delay_ms": [5, 15], "outcome_timeout_s": 10, "wait_call_max_s": 10}


@pytest.fixture
def setup(monkeypatch, browser_ws):
    monkeypatch.setattr(tools, "_getter", lambda key, default: CFG.get(key, default))
    monkeypatch.setattr(security, "problems", lambda cfg=None: [])
    monkeypatch.setattr(security, "is_shared_chat", lambda: False)
    monkeypatch.setattr(hooks, "_bypass", lambda: False)
    quotes.unlock()

    def use(page, limit="100"):
        target = page.send("Target.getTargetInfo", session=page.session)["targetInfo"]["targetId"]
        monkeypatch.setattr(Page, "for_task", classmethod(lambda cls, task_id: cls.connect(browser_ws, target)))
        store.save([Card(alias="main", holder="Jane Doe", pan="4242424242424242", exp_month=12, exp_year=2030,
                         cvc="123", default=True, limits={"EUR": limit})])
    return use


def call(name, **args):
    return json.loads(tools.HANDLERS[name](args, task_id="t"))


def prepare(**kw):
    return call("simplepay_prepare", **{"amount": "12.50", "currency": "EUR", "merchant": "Shop",
                                        "description": "Socks", "language": "en"} | kw)


def approve(quote_id, choice="once"):
    r = hooks.pre_tool_call("simplepay_pay", {"quote_id": quote_id}, tool_call_id="c1", task_id="t")
    assert r["action"] == "approve"
    hooks.post_approval_response(pattern_key="plugin_rule:" + r["rule_key"], choice=choice, tool_call_id="c1")
    return r


def number(page):
    return call_on(page, find_fields(page).refs["number"], "e => e.value")


def test_plain_pay_succeeds(open_page, origins, setup):
    page = open_page(f"{origins[0]}/plain.html")
    setup(page)
    assert call("simplepay_cards")["cards"][0]["card"] == "VISA •••• 4242"
    q = prepare()
    assert q["origin"] == origins[0] and q["amount"] == "12.50" and q["warnings"] == []
    assert q["fields"] == ["cvc", "exp", "name", "number"]
    assert "Pay **" + origins[0] in approve(q["quote_id"])["message"]
    r = call("simplepay_pay", quote_id=q["quote_id"])
    assert r["status"] == "succeeded" and r["message"] == "Payment succeeded."
    assert ledger.get(r["payment_id"])["card"] == "VISA •••• 4242"
    assert not quotes.locked()
    assert "already used" in call("simplepay_pay", quote_id=q["quote_id"])["error"]


def test_pay_without_approval_types_nothing(open_page, origins, setup):
    page = open_page(f"{origins[0]}/plain.html")
    setup(page)
    q = prepare()
    approve(q["quote_id"], choice="deny")
    r = call("simplepay_pay", quote_id=q["quote_id"])
    assert r["code"] == "approval_required"
    assert number(page) == "" and page.evaluate(page.session, "keys.length") == 0
    assert ledger.history() == []


def test_stripe_3ds_then_wait(open_page, origins, setup, wait_for):
    page = open_page(f"{origins[0]}/stripe.html?o={origins[1]}", frames=3)
    setup(page)
    q = prepare(amount="20", language="ru")
    assert q["amount"] == "20" and q["warnings"] == ["⚠ Сумма не проверена: итог на странице прочитать не удалось."]
    approve(q["quote_id"])
    r = call("simplepay_pay", quote_id=q["quote_id"])
    assert r["status"] == "awaiting_3ds" and r["message"] == "Подтвердите платёж в приложении банка."
    assert not quotes.locked()
    wait_for(lambda: page.evaluate(page.session, "typeof ok !== 'undefined'"))
    page.evaluate(page.session, "ok.click()")
    w = call("simplepay_wait", payment_id=r["payment_id"])
    assert w["status"] == "succeeded"
    assert ledger.get(r["payment_id"])["status"] == "succeeded"


def test_amount_mismatch(open_page, origins, setup):
    setup(open_page(f"{origins[0]}/plain.html"))
    r = prepare(amount="10")
    assert r["code"] == "amount_mismatch" and "12.50 EUR" in r["error"] and "10 EUR" in r["error"]
    q = prepare(amount="10", accept_amount_mismatch=True)
    assert q["amount"] == "12.50" and "agent said 10 EUR" in q["warnings"][0]


def test_over_limit(open_page, origins, setup):
    setup(open_page(f"{origins[0]}/plain.html"), limit="12")
    r = prepare()
    assert r["code"] == "over_limit" and "12 EUR" in r["error"]


def test_duplicate(open_page, origins, setup):
    setup(open_page(f"{origins[0]}/plain.html"))
    ledger.record(origins[0], "12.5", "EUR", "VISA •••• 4242", "succeeded")
    assert prepare()["code"] == "possible_duplicate"
    q = prepare(force_duplicate=True)
    assert "recently" in q["warnings"][0]
