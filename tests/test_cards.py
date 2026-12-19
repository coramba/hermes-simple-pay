import datetime as dt
from decimal import Decimal

from simple_pay import cards
from simple_pay.cards import Card


def test_luhn():
    assert cards.luhn("4242424242424242")
    assert cards.luhn("378282246310005")
    assert not cards.luhn("4242424242424241")
    assert not cards.luhn("4242")
    assert not cards.luhn("42424242424242x2")


def test_brand():
    cases = {
        "4242424242424242": "visa", "5555555555554444": "mastercard", "2223003122003222": "mastercard",
        "378282246310005": "amex", "6011111111111117": "discover", "3566002020360505": "jcb",
        "36227206271667": "diners", "6200000000000005": "unionpay", "6759649826438453": "maestro",
        "9999999999999995": "card",
    }
    for pan, brand in cases.items():
        assert cards.detect_brand(pan) == brand, pan


def test_mask_and_summary():
    c = Card(alias="p", holder="h", pan="4242424242424242", exp_month=3, exp_year=2030, cvc="123")
    assert c.label == "VISA •••• 4242"
    s = c.summary()
    assert s["expiry"] == "03/30" and "4242424242424242" not in str(s) and "123" not in str(s)


def test_expiry():
    assert cards.parse_expiry("03/30") == (3, 2030)
    assert cards.parse_expiry("3/2031") == (3, 2031)
    assert cards.parse_expiry("13/30") is None
    c = Card(alias="p", holder="h", pan="4242424242424242", exp_month=5, exp_year=2026, cvc="123")
    assert not cards.is_expired(c, dt.date(2026, 5, 31))
    assert cards.is_expired(c, dt.date(2026, 6, 1))


def test_cvc():
    assert cards.cvc_ok("123", "visa") and not cards.cvc_ok("1234", "visa")
    assert cards.cvc_ok("1234", "amex") and not cards.cvc_ok("123", "amex")


def test_limits():
    c = Card(alias="p", holder="h", pan="4242424242424242", exp_month=5, exp_year=2099, cvc="123",
             limits={"EUR": "100"})
    assert cards.check_limit(c, "100", "eur")[:2] == ("ok", "check.limit_ok")
    assert cards.check_limit(c, Decimal("100.01"), "EUR")[:2] == ("fail", "check.over_limit")
    assert cards.check_limit(c, "1", "USD")[:2] == ("warn", "check.no_limit")
