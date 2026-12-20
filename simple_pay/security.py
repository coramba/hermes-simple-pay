"""Setup checks shared by `doctor` and pay. Hermes imports stay inside functions (tests monkeypatch)."""

import os
import stat

from . import paths


def _hermes_config() -> dict:
    from hermes_cli.config import load_config_readonly
    return load_config_readonly() or {}


def plugin_settings() -> dict:
    """This plugin's settings from config.yaml (for the CLI, which has no plugin ctx)."""
    return ((_hermes_config().get("plugins") or {}).get("entries") or {}).get("simple-pay", {}).get("settings") or {}


def _backend(hcfg: dict) -> str:
    return str((hcfg.get("terminal") or {}).get("backend") or "local").lower()


def _loose(path, allowed: int) -> bool:
    return path.exists() and stat.S_IMODE(path.stat().st_mode) & ~allowed != 0


def insecure_allowed(cfg: dict) -> bool:
    """Only a real `true` counts: a string such as "no" must not switch the checks off."""
    return cfg.get("allow_insecure") is True


def problems(cfg: dict | None = None, *, this_process: bool = True) -> list[str]:
    """i18n keys of setup problems that refuse a payment; empty when `allow_insecure` is true.
    `this_process=False` judges the isolation setting only: the settings page backend of a secondary agent runs in
    Hermes' plugin host by design, while that agent's payments still run in-process."""
    if insecure_allowed(cfg or {}):
        return []
    from agent.file_safety import get_read_block_error
    hcfg, d = _hermes_config(), paths.dir_path()
    out = []
    if _backend(hcfg) == "local":
        out.append("security.backend_local")
    if not get_read_block_error(str(d / paths.CARDS)):
        out.append("security.not_denied")
    if (_loose(d, 0o700) or any(_loose(d / n, 0o600) for n in (paths.KEY, paths.CARDS, paths.LEDGER))):
        out.append("security.loose_modes")
    isolation = str((hcfg.get("plugins") or {}).get("isolation") or "in_process").strip().lower().replace("-", "_")
    if isolation != "in_process" or (this_process and os.environ.get("HERMES_PLUGIN_HOST_PROCESS") == "1"):
        out.append("security.not_in_process")
    return out


def _bypass_keys(hcfg: dict) -> list[str]:
    """Settings under which Hermes approves without asking: approvals.mode off or YOLO."""
    out = []
    if str((hcfg.get("approvals") or {}).get("mode", "")).lower() == "off":
        out.append("security.warn_approvals_off")
    if os.environ.get("HERMES_YOLO_MODE", "").strip().lower() in ("1", "true", "yes", "on"):
        out.append("security.warn_yolo")
    return out


def approvals_bypassed() -> bool:
    return bool(_bypass_keys(_hermes_config()))


def warnings() -> list[str]:
    """i18n keys of non-blocking risks for `doctor`."""
    hcfg = _hermes_config()
    approvals = hcfg.get("approvals") or {}
    out = ["security.warn_browser_exec"]
    if _backend(hcfg) == "local":
        out.append("security.warn_execute_code")
    out += _bypass_keys(hcfg)
    if approvals.get("approvers", ["*"]) == ["*"]:
        out.append("security.warn_approvers_any")
    return out


def is_shared_chat() -> bool:
    """True for group/channel/thread chats, or a messaging platform turn without a single known user."""
    from gateway.session_context import get_session_env
    if get_session_env("HERMES_SESSION_CHAT_TYPE") not in ("", "dm"):
        return True
    return bool(get_session_env("HERMES_SESSION_PLATFORM")) and not (
        get_session_env("HERMES_SESSION_USER_ID") and get_session_env("HERMES_SESSION_ACTOR_ID"))
