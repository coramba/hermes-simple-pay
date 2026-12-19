from decimal import Decimal

import pytest

from simple_pay.cdp.detect import parse_money
from simple_pay.cdp.outcome import classify


@pytest.mark.parametrize("text, expected", [
    ("Pay 12,50 €", (Decimal("12.50"), "EUR")),
    ("€12.50", (Decimal("12.50"), "EUR")),
    ("EUR 1 234,56", (Decimal("1234.56"), "EUR")),
    ("$1,234.56", (Decimal("1234.56"), "USD")),
    ("Gesamt: 1.234,56 €", (Decimal("1234.56"), "EUR")),
    ("Итого 990 ₽", (Decimal("990"), "RUB")),
    ("Total 1234,5 CHF", (Decimal("1234.5"), "CHF")),
    ("Zapłać 49,99 zł", (Decimal("49.99"), "PLN")),
    ("Total: 19.99", (Decimal("19.99"), None)),
    ("Pay now", None),
    ("2 items", None),
])
def test_parse_money(text, expected):
    assert parse_money(text) == expected


@pytest.mark.parametrize("urls, text, status", [
    (["https://shop.example/checkout"], "Your card was declined.", "failed"),
    (["https://shop.example/checkout"], "Zahlung abgelehnt", "failed"),
    (["https://shop.example/checkout", "https://hooks.stripe.com/3d_secure_2/challenge"], "", "awaiting_3ds"),
    (["https://bank.example/acs/auth"], "", "awaiting_3ds"),
    (["https://shop.example/checkout/success"], "", "succeeded"),
    (["https://shop.example/x"], "Спасибо! Заказ оформлен", "succeeded"),
    (["https://shop.example/x"], "Vielen Dank für Ihre Bestellung", "succeeded"),
    (["https://shop.example/checkout", "https://newassets.hcaptcha.com/#frame=challenge"], "Card details", "unknown"),
])
def test_classify(urls, text, status):
    assert classify(urls, text) == status


def test_for_task_without_supervisor():
    from simple_pay.cdp.client import BrowserNotReady, Page

    with pytest.raises(BrowserNotReady):
        Page.for_task("no-such-task")
