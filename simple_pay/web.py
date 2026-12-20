"""Webapp/Desktop page backend: status, cards, history. Returns masked card data only, never the number or CVC."""

import sys
from pathlib import Path
from urllib.parse import urlsplit

from . import cards, chat, cli, ledger, paths, security, store, tools
from .i18n import Refuse, _catalog, t

_FIELDS = ("alias", "holder", "pan", "expiry", "cvc", "limits")


def _ok(**data) -> dict:
    return {"ok": True, **data}


def _fail(message: str, **data) -> dict:
    return {"ok": False, "error": message, **data}


def agent() -> str:
    """The Hermes profile this request runs for, from its home: <root>/profiles/<name>, else "default".
    The page cannot pick it: Hermes routes plugin calls to the agent of the chat the user has open."""
    home = paths.hermes_home()
    return home.name if home.parent.name == "profiles" else "default"


def guarded(fn):
    """Refusals and store/key errors become {"ok": false, "error"}; messages never carry card data.
    Every answer names the agent it came from."""
    def wrapper(*args, **kwargs):
        lang = tools.default_lang()
        try:
            result = fn(lang, *args, **kwargs)
        except Refuse as e:
            result = _fail(t(e.key, lang, **e.vars))
        except RuntimeError as e:
            result = _fail(t("cli.error", lang, message=e))
        return {**result, "agent": agent()}
    return wrapper


def strings() -> dict:
    """The page's own texts (`web.*` keys, prefix dropped) in the plugin's language, English per missing key."""
    lang = tools.default_lang()
    keys = [k for k in _catalog("en") if k.startswith("web.")]
    return {"agent": agent(), "lang": lang, "strings": {k[4:]: t(k, lang) for k in keys}}


def _card(c: cards.Card, lang) -> dict:
    s = c.summary()
    return {"alias": c.alias, "card": s["card"], "expiry": s["expiry"], "expired": s["expired"],
            "default": c.default, "limits": cli._fmt_limits(c.limits, lang),
            "limits_raw": " ".join(f"{cur}={v}" for cur, v in sorted(c.limits.items()))}


def _loaded_policy() -> str | None:
    """agent_policy the agent half registered with. Hermes imports the page backend as a separate copy of this
    package whose register() never ran, so read it from the agent's copy; None when that is not in this process."""
    me = Path(chat.__file__).resolve()
    for name, m in list(sys.modules.items()):
        if name.endswith(".chat") and m is not chat and Path(getattr(m, "__file__", None) or ".").resolve() == me:
            return getattr(m, "loaded_policy", None)
    return None


@guarded
def status(lang) -> dict:
    cfg = tools.config()
    configured = "strict" if cfg["agent_policy"] == "strict" else "relaxed"
    problems = security.problems(this_process=False)
    payments = "ok" if not problems else "insecure" if security.insecure_allowed(security.plugin_settings()) \
        else "refused"
    return _ok(version=chat._version(), policy=_loaded_policy() or configured, policy_configured=configured,
               language=lang,
               payments=payments, problems=[t(k, lang) for k in problems],
               warnings=[t(k, lang) for k in security.warnings()])


def _manage() -> bool:
    """Card changes from the page need webapp_cards: a real `true` only, like allow_insecure."""
    return tools.config()["webapp_cards"] is True


def managed(fn):
    """Card changes: only with webapp_cards on, and only on the agent the page showed (`expected`), so a chat
    switched to another agent in between cannot redirect a remove or an add."""
    def wrapper(lang, *args, expected: str | None = None, **kwargs):
        if not _manage():
            raise Refuse("web.manage_off")
        if expected is not None and expected != agent():
            raise Refuse("web.agent_changed", agent=agent())
        return fn(lang, *args, **kwargs)
    return wrapper


@guarded
def card_list(lang) -> dict:
    return _ok(cards=[_card(c, lang) for c in store.load()], manage=_manage())


@guarded
@managed
def card_add(lang, body: dict) -> dict:
    """Validate every field at once so the form can mark each bad one; saves only when all pass."""
    f = {k: str((body or {}).get(k) or "") for k in _FIELDS}
    all_cards, errors = store.load(), {}

    def check(field, fn):
        try:
            return fn()
        except Refuse as e:
            errors[field] = t(e.key, lang, **e.vars)

    alias = check("alias", lambda: cli.check_alias(f["alias"], all_cards))
    pan = check("pan", lambda: cli.check_pan(f["pan"])) or ""
    card = cards.Card(alias=alias or "", holder=f["holder"].strip(), pan=pan or "0000", exp_month=0, exp_year=0,
                      cvc="", default=not all_cards)
    check("expiry", lambda: cli.check_expiry(f["expiry"], card))
    if pan:
        card.cvc = check("cvc", lambda: cli.check_cvc(f["cvc"], card.brand)) or ""
    card.limits = check("limits", lambda: cli.parse_limits(f["limits"].split())) or {}
    if errors:
        return _fail(t("web.form_invalid", lang), errors=errors)
    store.save(all_cards + [card])
    return _ok(message=t("cli.card_added", lang, card=card.label, alias=card.alias))


@guarded
@managed
def card_default(lang, alias: str) -> dict:
    return _ok(message=t("cli.default_set", lang, alias=cli.make_default(alias).alias))


@guarded
@managed
def card_remove(lang, alias: str) -> dict:
    return _ok(message=t("cli.card_removed", lang, alias=cli.remove_card(alias).alias))


@guarded
@managed
def card_limits(lang, alias: str, limits: str) -> dict:
    card = cli.set_limits(alias, str(limits or "").split(), replace=True)
    return _ok(message=t("cli.limits_set", lang, alias=card.alias, limits=cli._fmt_limits(card.limits, lang)))


@guarded
def history(lang, n: int = 20) -> dict:
    return _ok(payments=[{"ts": e["ts"], "site": urlsplit(e["origin"]).hostname or e["origin"],
                          "amount": e["amount"], "currency": e["currency"], "card": e["card"],
                          "status": e["status"]} for e in ledger.history(max(1, min(int(n), 100)))])
