import itertools
from decimal import Decimal

import pytest

from simple_pay.cdp import humanize, mask, outcome
from simple_pay.cdp.client import FieldsNotFound
from simple_pay.cdp.detect import call_on, find_fields, page_total

CARD = {"number": "4242424242424242", "exp": "12/30", "exp_month": "12", "exp_year": "2030", "cvc": "123",
        "name": "Jane Doe"}
FAST = (10, 20)
VALUE = "e => e.value"


def values(page, fields):
    return {k: call_on(page, ref, VALUE) for k, ref in fields.refs.items()}


def test_plain_form_fill_trusted_and_success(open_page, origins):
    page = open_page(f"{origins[0]}/plain.html")
    fields = find_fields(page)
    assert set(fields.refs) == {"number", "exp", "cvc", "name"}
    assert fields.signature() == find_fields(page).signature()
    assert page_total(page) == (Decimal("12.50"), "EUR")

    call_on(page, fields.refs["name"], "e => { e.value = 'Den'; }")  # prefilled: typing must replace it
    mask.apply(page, fields)
    humanize.fill(page, fields, CARD)  # default 60-180 ms delays
    assert values(page, fields) == {"number": "4242424242424242", "exp": "12/30", "cvc": "123", "name": "Jane Doe"}

    keys = page.evaluate(page.session, "keys")
    assert len(keys) == 4 + 16 + 5 + 3 + 8 and all(trusted for trusted, _ in keys)
    gaps = [b[1] - a[1] for a, b in itertools.pairwise(keys)]
    assert min(gaps) >= 50

    style = call_on(page, fields.refs["number"], "e => { const s = getComputedStyle(e); return [s.color, s.webkitTextSecurity]; }")
    assert style == ["rgba(0, 0, 0, 0)", "disc"]

    humanize.click(page, fields.submit)
    assert outcome.watch(page, 10) == "succeeded"
    assert mask.fields_gone(page, fields)


def test_split_selects_german_labels(open_page, origins):
    page = open_page(f"{origins[0]}/split.html")
    fields = find_fields(page)
    assert set(fields.refs) == {"number", "exp_month", "exp_year", "cvc"}
    assert fields.refs["exp_month"].tag == "select" and fields.submit is not None
    assert page_total(page) == (Decimal("1234.56"), "EUR")
    humanize.fill(page, fields, CARD, FAST)
    assert values(page, fields) == {"number": "4242424242424242", "exp_month": "12", "exp_year": "2030", "cvc": "123"}

    mask.clear(page, fields)
    assert call_on(page, fields.refs["number"], VALUE) == ""
    assert not mask.fields_gone(page, fields)


@pytest.mark.parametrize("same_origin", [False, True])
def test_iframe_card_fields(open_page, origins, same_origin):
    other = origins[0] if same_origin else origins[1]
    page = open_page(f"{origins[0]}/iframe.html?o={other}", frames=0 if same_origin else 1)
    fields = find_fields(page)
    ref = fields.refs["number"]
    assert ref.frame_origin == other
    assert (" >>> " in ref.selector) == same_origin
    assert (ref.session_id == page.session) == same_origin
    assert page_total(page) == (Decimal("1234.56"), "USD")

    mask.apply(page, fields)
    humanize.fill(page, fields, CARD, FAST)
    assert values(page, fields) == {"number": "4242424242424242", "exp": "12/30", "cvc": "123"}
    assert call_on(page, ref, "e => getComputedStyle(e).color") == "rgba(0, 0, 0, 0)"


def test_stripe_like_iframes_then_3ds(open_page, origins, wait_for):
    page = open_page(f"{origins[0]}/stripe.html?o={origins[1]}", frames=3)
    fields = find_fields(page)
    assert len({r.session_id for r in fields.refs.values()}) == 3
    assert fields.signature() == (("cvc", origins[1]), ("exp", origins[1]), ("number", origins[1]))
    assert page_total(page) is None

    mask.apply(page, fields)
    humanize.fill(page, fields, CARD, FAST)
    assert values(page, fields) == {"number": "4242 4242 4242 4242", "exp": "12/30", "cvc": "123"}

    assert outcome.watch(page, 1) == "unknown"
    humanize.click(page, fields.submit)
    assert outcome.watch(page, 10) == "awaiting_3ds"
    page.evaluate(page.session, "ok.click()")
    assert outcome.watch(page, 10, wait_3ds=True) == "succeeded"
    assert wait_for(lambda: mask.fields_gone(page, fields))


def test_waits_for_late_card_iframes(open_page, origins):
    page = open_page(f"{origins[0]}/late.html?o={origins[1]}")
    with pytest.raises(FieldsNotFound):
        find_fields(page)  # the iframes are not there yet
    fields = find_fields(page, wait=10)
    assert fields.signature() == (("cvc", origins[1]), ("exp", origins[1]), ("number", origins[1]))


def test_no_card_fields(open_page, origins):
    page = open_page(f"{origins[0]}/success.html")
    with pytest.raises(FieldsNotFound) as e:
        find_fields(page)
    assert e.value.missing == ["number", "exp", "cvc"]
    assert e.value.frames == [origins[0]]


def test_field_hints(open_page, origins):
    page = open_page(f"{origins[0]}/plain.html")
    fields = find_fields(page, field_hints={"name": "input[name=search]"}, submit_hint="form > button")
    assert call_on(page, fields.refs["name"], "e => e.name") == "search"
    assert call_on(page, fields.submit, "e => e.innerText") == "Pay 12,50 €"
