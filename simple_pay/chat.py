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
SEP = "─" * 16
_LOCAL = ("", "cli", "tui", "desktop", "local")  # Hermes' own clients: no markdown code spans, no link previews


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


def _payment(e: dict, code: bool) -> str:
    # host in `code` on messaging apps: they would otherwise link it and show the shop's page preview
    host = urlsplit(e["origin"]).hostname or e["origin"]
    host = f"`{host}`" if code else host
    when = datetime.fromtimestamp(e["ts"]).strftime("%Y-%m-%d %H:%M")
    return f"{_ICONS.get(e['status'], '❔')} {when} · {host} · {e['amount']} {e['currency']} · {e['card']}"


def _cards(lang) -> list[str]:
    all_cards = store.load()
    if not all_cards:
        return [t("cli.no_cards", lang)]
    out = [t("chat.cards_title", lang, n=len(all_cards)), SEP]
    for c in all_cards:
        s = c.summary()
        marks = " · ⚠️ " + t("cli.mark_expired", lang) if s["expired"] else ""
        out += [f"{'⭐' if c.default else '▫️'} {c.alias}",
                f"    {s['card']} · {s['expiry']} · {cli._fmt_limits(c.limits, lang)}{marks}"]
    return out


def _history(lang, code) -> list[str]:
    entries = ledger.history(10)
    if not entries:
        return [t("cli.history_empty", lang)]
    return [t("chat.history_title", lang, n=len(entries)), SEP, *(_payment(e, code) for e in entries)]


def _payments(lang) -> list[str]:
    """One allowed/refused line plus the problems behind it."""
    problems = security.problems()
    key = "chat.payments_ok" if not problems else "chat.payments_insecure" \
        if security.insecure_allowed(security.plugin_settings()) else "chat.payments_refused"
    return [t(key, lang), *(f"✗ {t(k, lang)}" for k in problems)]


def _doctor(lang) -> list[str]:
    out = [t("chat.doctor_title", lang), SEP, *_payments(lang)]
    if warnings := security.warnings():
        out += [SEP, t("chat.warnings_title", lang), *(f"• {t(k, lang)}" for k in warnings)]
    return out


def _status(lang, code) -> list[str]:
    cfg = tools.config()
    configured = cfg["agent_policy"] if cfg["agent_policy"] == "strict" else "relaxed"
    out = [t("chat.title", lang, version=_version()), SEP,
           t("chat.policy", lang, policy=loaded_policy) if configured == loaded_policy else
           t("chat.policy_pending", lang, active=loaded_policy, configured=configured),
           t("chat.language", lang, code=lang)]
    all_cards = store.load()
    default = next((c for c in all_cards if c.default), None)
    out.append(t("chat.cards", lang, n=len(all_cards), card=default.label, alias=default.alias) if default
               else t("cli.no_cards", lang))
    if last := ledger.history(1):
        out += [SEP, t("chat.last_payment", lang), _payment(last[0], code)]
    out += [SEP, *_payments(lang)]
    if n := len(security.warnings()):
        out.append(t("chat.warnings", lang, n=n))
    return out


def handle(raw_args: str = "", *, source=None, platform: str = "", **_) -> str:
    lang, code = tools.default_lang(), str(platform or "").lower() not in _LOCAL
    if source is not None and str(getattr(source, "chat_type", "") or "dm") != "dm":
        return t("chat.private_only", lang)
    sub = (raw_args or "").strip().lower() or "status"
    try:
        if sub == "status":
            lines = _status(lang, code)
        elif sub == "cards":
            lines = _cards(lang)
        elif sub == "history":
            lines = _history(lang, code)
        elif sub == "doctor":
            lines = _doctor(lang)
        else:
            lines = [t("chat.help", lang)]
    except RuntimeError as e:  # store/key errors: messages never carry card data
        lines = [t("cli.error", lang, message=e)]
    return "\n".join(lines)
