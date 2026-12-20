"""`/simplepay` chat command: plugin status without making a payment. Masked data only."""

import re
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from . import cli, ledger, security, store, tools
from .i18n import t

ROOT = Path(__file__).resolve().parent.parent
loaded_policy = "relaxed"  # agent_policy at register(); a changed setting applies after a reload
_ICONS = {"succeeded": "✅", "failed": "❌", "awaiting_3ds": "⏳", "unknown": "❔"}


def _version() -> str:
    try:
        m = re.search(r"^version:\s*(\S+)", (ROOT / "plugin.yaml").read_text(encoding="utf-8"), re.M)
        version = m[1] if m else "?"
    except OSError:
        version = "?"
    try:
        commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True, timeout=2).stdout.strip()
    except Exception:
        commit = ""
    return f"{version} · {commit}" if commit else version


def _payment(e: dict) -> str:
    # host in `code`: chat apps would otherwise link it and show the shop's page preview
    host = urlsplit(e["origin"]).hostname or e["origin"]
    when = datetime.fromtimestamp(e["ts"]).strftime("%Y-%m-%d %H:%M")
    return f"{_ICONS.get(e['status'], '❔')} {when} · `{host}` · {e['amount']} {e['currency']} · {e['card']}"


def _cards(lang) -> list[str]:
    out = []
    for c in store.load():
        s = c.summary()
        marks = [t("cli.mark_default", lang)] * c.default + [t("cli.mark_expired", lang)] * s["expired"]
        out.append(f"• {c.alias} · {s['card']} · {s['expiry']} · {cli._fmt_limits(c.limits, lang)}"
                   + (f" ({', '.join(marks)})" if marks else ""))
    return out or [t("cli.no_cards", lang)]


def _status(lang) -> list[str]:
    cfg = tools.config()
    configured = cfg["agent_policy"] if cfg["agent_policy"] == "strict" else "relaxed"
    out = [t("chat.title", lang, version=_version()), "",
           t("chat.policy", lang, policy=loaded_policy) if configured == loaded_policy else
           t("chat.policy_pending", lang, active=loaded_policy, configured=configured),
           t("chat.language", lang, code=lang)]
    all_cards = store.load()
    default = next((c for c in all_cards if c.default), None)
    out.append(t("chat.cards", lang, n=len(all_cards), card=default.label, alias=default.alias) if default
               else t("cli.no_cards", lang))
    if last := ledger.history(1):
        out += ["", t("chat.last_payment", lang), _payment(last[0])]
    problems = security.problems()
    out += ["", t("chat.payments_ok" if not problems else "chat.payments_insecure"
                  if security.insecure_allowed(security.plugin_settings()) else "chat.payments_refused", lang)]
    out += [f"✗ {t(k, lang)}" for k in problems]
    if n := len(security.warnings()):
        out.append(t("chat.warnings", lang, n=n))
    return out


def handle(raw_args: str = "", *, source=None, **_) -> str:
    lang = tools.default_lang()
    if source is not None and str(getattr(source, "chat_type", "") or "dm") != "dm":
        return t("chat.private_only", lang)
    sub = (raw_args or "").strip().lower() or "status"
    try:
        if sub == "status":
            lines = _status(lang)
        elif sub == "cards":
            lines = _cards(lang)
        elif sub == "history":
            lines = [_payment(e) for e in ledger.history(10)] or [t("cli.history_empty", lang)]
        elif sub == "doctor":
            lines = cli.doctor_lines(lang)[0]
        else:
            lines = [t("chat.usage", lang)]
    except RuntimeError as e:  # store/key errors: messages never carry card data
        lines = [t("cli.error", lang, message=e)]
    return "\n".join(lines)
