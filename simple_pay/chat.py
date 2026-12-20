"""`/simplepay` chat command: plugin status without making a payment. Masked data only."""

import re
import subprocess
from pathlib import Path

from . import cli, ledger, store, tools
from .i18n import t

ROOT = Path(__file__).resolve().parent.parent
loaded_policy = "relaxed"  # agent_policy at register(); a changed setting applies after a reload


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
    return f"{version} ({commit})" if commit else version


def _status(lang) -> list[str]:
    cfg = tools.config()
    configured = cfg["agent_policy"] if cfg["agent_policy"] == "strict" else "relaxed"
    out = [t("chat.title", lang, version=_version()),
           t("chat.policy", lang, policy=loaded_policy) if configured == loaded_policy else
           t("chat.policy_pending", lang, active=loaded_policy, configured=configured),
           t("chat.language", lang, code=lang)]
    all_cards = store.load()
    default = next((c for c in all_cards if c.default), None)
    out.append(t("chat.cards", lang, n=len(all_cards), card=default.label, alias=default.alias) if default
               else t("cli.no_cards", lang))
    if last := ledger.history(1):
        out.append(t("chat.last_payment", lang, payment=cli.history_line(last[0])))
    return out + cli.doctor_lines(lang)[0]


def handle(raw_args: str = "", *, source=None, **_) -> str:
    lang = tools.default_lang()
    if source is not None and str(getattr(source, "chat_type", "") or "dm") != "dm":
        return t("chat.private_only", lang)
    sub = (raw_args or "").strip().lower() or "status"
    try:
        if sub == "status":
            lines = _status(lang)
        elif sub == "cards":
            lines = cli.card_lines(lang)
        elif sub == "history":
            lines = cli.history_lines(10, lang)
        else:
            lines = [t("chat.usage", lang)]
    except RuntimeError as e:  # store/key errors: messages never carry card data
        lines = [t("cli.error", lang, message=e)]
    return "\n".join(lines)
