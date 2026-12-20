"""Agent tools. Handlers never raise and never return card data: only aliases, masked labels and statuses."""

import json
import logging
import re
import time
from contextlib import suppress
from urllib.parse import urlsplit

from . import cards, hooks, i18n, ledger, quotes, security, store
from .cdp import detect, humanize, mask, outcome
from .cdp.client import BrowserNotReady, CdpError, FieldsNotFound, FillError, Page
from .i18n import Refuse
from .keys import KeyStoreError

logger = logging.getLogger(__name__)

DEFAULTS = {
    "language": "auto", "outcome_timeout_s": 60, "three_ds_timeout_s": 600, "wait_call_max_s": 240,
    "quote_ttl_s": 600, "duplicate_window_s": 600, "typing_delay_ms": [60, 180],
    "locked_tools": ["browser_exec", "browser_cdp", "browser_dialog", "browser_vault", "vision_analyze",
                     "computer_use", "desktop_preview", "drive_preview", "annotate_preview"],
    "allow_insecure": False, "agent_policy": "relaxed", "webapp_cards": False,
}
FIELDS_WAIT_S = 8  # prepare: how long to wait for card iframes that are still loading
_getter = None  # ctx.get_config, set by register()
_submitted: dict[str, tuple] = {}  # payment_id -> (task_id, submitted_at, lang)


def config() -> dict:
    """Plugin settings: through ctx in the agent half, else (CLI, page backend) read from config.yaml."""
    if _getter:
        return {k: _getter(k, v) for k, v in DEFAULTS.items()}
    settings = security.plugin_settings()
    return {k: settings.get(k, v) for k, v in DEFAULTS.items()}


def default_lang() -> str:
    return i18n.resolve_lang(None, config()["language"])



def _ok(**data) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _safe(fn):
    """Turn every failure into a sanitized, localized {"error", "code"} result."""
    def wrapper(args, task_id=None, **_):
        args = dict(args or {})  # pay sets "language" from the quote
        try:
            return fn(args, task_id, i18n.resolve_lang(args.get("language"), config()["language"]))
        except Refuse as e:
            key, vars = e.key, e.vars
        except FieldsNotFound as e:
            # Which frames were searched and what was missing: origins only, never page content.
            logger.warning("simple-pay %s: card fields missing %s; frames searched: %s", fn.__name__, e.missing, e.frames)
            lang = i18n.resolve_lang(args.get("language"), config()["language"])
            return json.dumps({"error": i18n.t("error.fields_not_found", lang), "code": "fields_not_found",
                               "missing": e.missing, "frames_searched": e.frames}, ensure_ascii=False)
        except BrowserNotReady:
            key, vars = "error.browser_not_ready", {}
        except FillError as e:
            key, vars = "error.fill_failed", {"kind": e.kind}
        except (CdpError, store.StoreError, KeyStoreError) as e:  # messages never carry page or card values
            return json.dumps({"error": str(e), "code": "browser_or_store"}, ensure_ascii=False)
        except Exception as e:
            logger.error("simple-pay %s failed: %s", fn.__name__, type(e).__name__)
            key, vars = "error.generic", {}
        lang = i18n.resolve_lang(args.get("language"), config()["language"])
        return json.dumps({"error": i18n.t(key, lang, **vars), "code": key.split(".")[-1]}, ensure_ascii=False)
    wrapper.__name__ = fn.__name__  # no functools.wraps: Hermes filters kwargs by the wrapper's own signature
    return wrapper


@_safe
def simplepay_cards(args, task_id, lang):
    return _ok(cards=[c.summary() for c in store.load()])


def _pick_card(alias):
    all_cards = store.load()
    if not all_cards:
        raise Refuse("error.no_cards")
    card = next((c for c in all_cards if c.alias == alias), None) if alias else \
        next((c for c in all_cards if c.default), all_cards[0])
    if card is None:
        raise Refuse("error.unknown_card", alias=alias)
    return card


def _host(site: str) -> str:
    return (urlsplit(site if "//" in site else "//" + site).hostname or "").removeprefix("www.")


# Hosted payment pages: the shop can't be confirmed from their address.
_PSPS = {"stripe.com": "Stripe", "paypal.com": "PayPal", "adyen.com": "Adyen", "mollie.com": "Mollie",
         "checkout.com": "Checkout.com", "braintreegateway.com": "Braintree", "worldpay.com": "Worldpay",
         "klarna.com": "Klarna", "revolut.com": "Revolut", "squareup.com": "Square", "square.link": "Square",
         "paddle.com": "Paddle", "lemonsqueezy.com": "Lemon Squeezy", "shopify.com": "Shopify",
         "sumup.com": "SumUp", "payu.com": "PayU", "przelewy24.pl": "Przelewy24", "gopay.com": "GoPay",
         "monei.com": "MONEI", "redsys.es": "Redsys", "nexi.it": "Nexi", "saferpay.com": "Saferpay",
         "datatrans.com": "Datatrans", "payrexx.com": "Payrexx", "wise.com": "Wise"}


def _domain(host: str) -> str:
    """Main domain: shop.example for pay.shop.example; keeps 3 labels for co.uk-style suffixes."""
    parts = host.split(".")
    n = 3 if len(parts) > 2 and re.fullmatch(r"(co|com|org|net|gov|ac|edu)\.[a-z]{2}", ".".join(parts[-2:])) else 2
    return ".".join(parts[-n:])


def _site_check(origin, expected):
    """ok when page and expected site share a main domain; warn on a known payment provider or no expected site."""
    host, want = _host(origin), _host(expected) if expected else ""
    if want and _domain(host) == _domain(want):
        return "ok", "check.site_ok", {"host": host, "expected": expected}
    if psp := _PSPS.get(_domain(host)):
        return "warn", "check.site_psp", {"host": host, "psp": psp}
    if not want:
        return "warn", "check.site_unchecked", {}
    return "fail", "check.site_mismatch", {"host": host, "expected": expected}


@_safe
def simplepay_prepare(args, task_id, lang):
    cfg = config()
    amount, currency = cards.parse_amount(args.get("amount")), str(args.get("currency") or "").strip().upper()
    if not amount or len(currency) != 3 or not currency.isalpha():
        raise Refuse("error.invalid_amount")
    card = _pick_card(args.get("card"))
    hints, submit_hint = args.get("field_hints") or {}, args.get("submit_hint")
    with Page.for_task(task_id) as page:
        origin = page.origin
        fields = detect.find_fields(page, hints, submit_hint, wait=FIELDS_WAIT_S)
        total = detect.page_total(page)

    charge, cur = (total[0], total[1] or currency) if total else (amount, currency)
    if total is None:
        amount_check = "warn", "check.amount_unverified", {}
    elif (charge, cur) == (amount, currency):
        amount_check = "ok", "check.amount_ok", {"amount": charge, "currency": cur}
    else:
        amount_check = "fail", "check.amount_mismatch", {"amount": charge, "currency": cur,
                                                          "agent_amount": f"{amount} {currency}"}
    dup = ledger.find_duplicate(origin, charge, cur, cfg["duplicate_window_s"])
    checks = [
        _site_check(origin, str(args.get("expected_site") or "").strip()),
        ("ok", "check.https_ok", {}) if urlsplit(origin).scheme == "https" else ("fail", "check.https_fail", {}),
        amount_check,
        max((cards.check_limit(card, a, c) for a, c in ((charge, cur), (amount, currency))),  # the worst one wins
            key=lambda c: ("ok", "warn", "fail").index(c[0])),
        ("fail", "check.card_expired", {}) if cards.is_expired(card) else ("ok", "check.card_ok", {}),
        ("fail", "check.duplicate", {"status": dup["status"]}) if dup else ("ok", "check.no_duplicate", {}),
    ]
    q = quotes.new(cfg["quote_ttl_s"], origin=origin, amount=charge, currency=cur,
                   merchant=str(args.get("merchant") or ""), description=str(args.get("description") or ""),
                   card_id=card.id, card_label=card.label, field_hints=hints, submit_hint=submit_hint, checks=checks,
                   lang=lang)
    return _ok(quote_id=q.id, origin=origin, amount=charge, currency=cur, card=card.label, fields=sorted(fields.refs),
               checks=hooks.checks(q), next="Call simplepay_pay with this quote_id; the user will be asked Yes/No.")


def _card_values(card_id) -> dict:
    card = next((c for c in store.load() if c.id == card_id), None)
    if card is None:
        raise Refuse("error.quote_expired")  # card removed since prepare
    m, y = card.exp_month, card.exp_year
    return {"number": card.pan, "exp": f"{m:02d}/{y % 100:02d}", "exp_month": f"{m:02d}", "exp_year": str(y),
            "cvc": card.cvc, "name": card.holder}


def _status(entry, lang, status=None) -> str:
    status = status or entry["status"]
    return _ok(payment_id=entry["id"], status=status, message=i18n.t(f"status.{status}", lang))


def _clearer(task_id, q):
    """Best-effort clear of the card fields on a fresh connection (old session ids are gone)."""
    def run():
        with suppress(Exception), Page.for_task(task_id) as page:
            mask.clear(page, detect.find_fields(page, q.field_hints, q.submit_hint))
    return run


@_safe
def simplepay_pay(args, task_id, lang):
    cfg, qid = config(), str(args.get("quote_id") or "")
    why = quotes.error_key(qid)
    q = quotes.consume(qid)  # single-use: refused unless a human approved this exact quote
    if q is None:
        raise Refuse(why or "error.approval_required")
    lang = args["language"] = q.lang
    if security.problems(cfg):
        raise Refuse("error.insecure_setup")
    if security.is_shared_chat():
        raise Refuse("error.group_chat")
    with Page.for_task(task_id) as page:
        fields = detect.find_fields(page, q.field_hints, q.submit_hint)
        if page.origin != q.origin:  # the user approved another site
            raise Refuse("error.fields_changed")
        quotes.lock(cfg["outcome_timeout_s"] + 30, _clearer(task_id, q))
        status, submitted = "failed", None
        try:
            mask.apply(page, fields)
            humanize.fill(page, fields, _card_values(q.card_id), tuple(cfg["typing_delay_ms"]))
            if not fields.submit:
                raise FillError("submit")
            humanize.click(page, fields.submit)
            status, submitted = "unknown", time.time()
            status = outcome.watch(page, cfg["outcome_timeout_s"])
        finally:
            with suppress(Exception):  # the lock expires on its own if this fails
                if status != "awaiting_3ds":
                    mask.clear(page, fields)
                if status != "awaiting_3ds" or mask.fields_gone(page, fields):
                    quotes.unlock()
            entry = ledger.record(q.origin, q.amount, q.currency, q.card_label, status)
            if submitted:
                _submitted[entry["id"]] = (task_id, submitted, lang)
    return _status(entry, lang)


@_safe
def simplepay_wait(args, task_id, lang):
    cfg, pid = config(), str(args.get("payment_id") or "")
    entry = ledger.get(pid)
    if entry is None:
        raise Refuse("error.unknown_payment")
    if entry["status"] not in ("awaiting_3ds", "unknown") or pid not in _submitted:
        return _status(entry, lang)
    tid, submitted, lang = _submitted[pid]
    deadline = submitted + cfg["three_ds_timeout_s"]
    status = entry["status"]
    if time.time() < deadline:
        with Page.for_task(tid) as page:
            status = outcome.watch(page, min(cfg["wait_call_max_s"], deadline - time.time()), wait_3ds=True)
    if status not in ("succeeded", "failed"):
        if time.time() < deadline:
            return _status(entry, lang, "still_waiting")
        status = "unknown"
    _submitted.pop(pid)
    quotes.unlock(clear=True)
    return _status(ledger.update(pid, status), lang)


HANDLERS = {f.__name__: f for f in (simplepay_cards, simplepay_prepare, simplepay_pay, simplepay_wait)}
