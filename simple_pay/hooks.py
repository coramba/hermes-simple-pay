"""Hermes hooks: approval gate for simplepay_pay, browser lock, store tripwire, card-number redaction."""

import re

from . import cards, i18n, paths, quotes, security

TRIPWIRE_TOOLS = {"terminal", "execute_code", "browser_exec", "browser_cdp", "process",
                  "read_file", "write_file", "patch", "search_files"}
_NEEDLES = ("vault/simple-pay", "cards.json.enc", "store.key", "payments.jsonl")  # the store, not the repo
_RULE = "plugin_rule:simplepay:"
_CONSENT = ("once", "session", "always")  # approval.gate.CONSENT_ANSWERS
_PAN = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")


def _block(key, lang=None, **vars) -> dict:
    from .tools import default_lang
    return {"action": "block", "message": i18n.t(key, lang or default_lang(), **vars)}


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)


def _bypass() -> bool:
    """YOLO or approvals.mode: off (only for a clear message; pay refuses without a human answer anyway)."""
    try:
        from approval.gate import is_approval_bypass_active
        return bool(is_approval_bypass_active())
    except Exception:
        return False


def _short(text, n=60) -> str:
    text = " ".join(re.sub(r"[*_`#\[\]]", " ", text).split())  # model text must not fake bold/links
    return text if len(text) <= n else text[:n - 1] + "…"


def warnings(q) -> list[str]:
    return ([i18n.t("approval.warn_amount_mismatch", q.lang, amount=q.amount, currency=q.currency,
                    agent_amount=q.agent_amount)] * ("amount_mismatch" in q.flags)
            + [i18n.t("approval.warn_amount_unverified", q.lang)] * ("amount_unverified" in q.flags)
            + [i18n.t("approval.warn_duplicate", q.lang)] * ("forced_duplicate" in q.flags))


def approval_message(q) -> str:
    title = i18n.t("approval.title", q.lang, origin=q.origin, amount=q.amount, currency=q.currency, card=q.card_label)
    desc = i18n.t("approval.description", q.lang, text=_short(" — ".join(filter(None, (q.merchant, q.description)))))
    return "\n".join([title, desc, *warnings(q)])


def pre_tool_call(tool_name, args, tool_call_id=None, task_id=None, **_):
    from .tools import config
    cfg = config()
    if quotes.locked() and tool_name in cfg["locked_tools"]:
        return _block("error.browser_locked")
    if tool_name in TRIPWIRE_TOOLS:
        needles = (str(paths.dir_path()).lower(), *_NEEDLES)
        if any(n in s.lower() for s in _strings(args) for n in needles):
            return _block("error.tripwire")
    if tool_name != "simplepay_pay":
        return None
    qid = str((args or {}).get("quote_id") or "")
    q = quotes.get_live(qid)
    if q is None:
        return _block(quotes.error_key(qid))
    if problems := security.problems(cfg):
        return {"action": "block", "message": "\n".join(i18n.t(k, q.lang) for k in ("error.insecure_setup", *problems))}
    if security.is_shared_chat():
        return _block("error.group_chat", q.lang)
    if _bypass():
        return _block("error.approvals_disabled", q.lang)
    quotes.mark_pending(qid, tool_call_id)
    return {"action": "approve", "message": approval_message(q), "rule_key": f"simplepay:{qid}"}


def post_approval_response(pattern_key=None, choice=None, tool_call_id=None, **_):
    """The only path to an approved quote: a human answered the gate (YOLO/off/grants fire no hook)."""
    if not (pattern_key or "").startswith(_RULE) or choice not in _CONSENT:
        return
    qid = pattern_key[len(_RULE):]
    q = quotes.get_live(qid)
    if q and (not tool_call_id or not q.tool_call_id or tool_call_id == q.tool_call_id):
        quotes.approve(qid)


def _redact(m):
    return "[card redacted]" if cards.luhn(cards.digits(m[0])) else m[0]


def transform_tool_result(result, **_):
    if not isinstance(result, str):
        return None
    out = _PAN.sub(_redact, result)
    return out if out != result else None
