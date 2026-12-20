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
                         cvc="123", default=True, limits={"EUR": limit} if limit else {})])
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
    assert q["origin"] == origins[0] and q["amount"] == "12.50"
    assert q["checks"] == ["🟡 Recipient not checked: the agent did not say where the order was placed",
                           "🔴 No secure connection (not HTTPS)", "🟢 The page shows the same amount: 12.50 EUR",
                           "🟢 Within the card limit of 100 EUR", "🟢 Card not expired", "🟢 No similar payment recently"]
    assert q["fields"] == ["cvc", "exp", "name", "number"]
    msg = approve(q["quote_id"])["message"]
    assert "Pay " + origins[0] + " " in msg and "\nChecks:\n" + "\n".join(q["checks"]) in msg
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
    assert q["amount"] == "20" and q["checks"][2] == "🟡 Сумма не проверена: итог на странице прочитать не удалось"
    approve(q["quote_id"])
    r = call("simplepay_pay", quote_id=q["quote_id"])
    assert r["status"] == "awaiting_3ds" and r["message"] == "Подтвердите платёж в приложении банка."
    assert not quotes.locked()
    wait_for(lambda: page.evaluate(page.session, "typeof ok !== 'undefined'"))
    page.evaluate(page.session, "ok.click()")
    w = call("simplepay_wait", payment_id=r["payment_id"])
    assert w["status"] == "succeeded"
    assert ledger.get(r["payment_id"])["status"] == "succeeded"


def test_amount_mismatch_shown_and_payable(open_page, origins, setup):
    setup(open_page(f"{origins[0]}/plain.html"))
    q = prepare(amount="10")
    assert q["amount"] == "12.50" and q["checks"][2] == "🔴 The page shows 12.50 EUR, but the agent said 10 EUR"
    approve(q["quote_id"])
    assert call("simplepay_pay", quote_id=q["quote_id"])["status"] == "succeeded"


@pytest.mark.parametrize("limit,line", [("12", "🔴 12.50 EUR is over the card limit of 12 EUR"),
                                        (None, "🟡 No card limit set for EUR")])
def test_limit(open_page, origins, setup, limit, line):
    setup(open_page(f"{origins[0]}/plain.html"), limit=limit)
    assert prepare()["checks"][3] == line


def test_duplicate(open_page, origins, setup):
    setup(open_page(f"{origins[0]}/plain.html"))
    ledger.record(origins[0], "12.5", "EUR", "VISA •••• 4242", "succeeded")
    assert prepare()["checks"][5] == "🔴 A similar payment was made recently (succeeded)"


def test_expected_site(open_page, origins, setup):
    setup(open_page(f"{origins[0]}/plain.html"))
    assert prepare(expected_site=origins[0])["checks"][0] == f"🟢 Site 127.0.0.1 matches {origins[0]}"
    assert prepare(expected_site="shop.example")["checks"][0] == "🔴 Site 127.0.0.1 does not match shop.example"


@pytest.mark.parametrize("origin,expected,level", [
    ("https://www.shop.example", "shop.example", "ok"),
    ("https://pay.shop.example", "https://www.shop.example/cart", "ok"),
    ("https://shop.example", "checkout.shop.example", "ok"),
    ("https://payments.wikimedia.org", "donate.wikimedia.org", "ok"),
    ("https://shop.co.uk", "pay.shop.co.uk", "ok"),
    ("https://evilshop.example", "shop.example", "fail"),
    ("https://shop-wikimedia.org", "wikimedia.org", "fail"),
    ("https://other.co.uk", "shop.co.uk", "fail"),
    ("https://checkout.stripe.com", "shop.example", "warn"),
    ("https://www.paypal.com", "", "warn"),
    ("https://shop.example", "", "warn"),
])
def test_site_check(origin, expected, level):
    assert tools._site_check(origin, expected)[0] == level
