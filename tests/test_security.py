import sys
import types

import pytest

from simple_pay import paths, security, store
from simple_pay.cards import Card


@pytest.fixture
def env(monkeypatch):
    values = {}
    mod = types.ModuleType("gateway.session_context")
    mod.get_session_env = lambda name, default="": values.get(name, default)
    monkeypatch.setitem(sys.modules, "gateway.session_context", mod)
    return values


@pytest.mark.parametrize("vals,shared", [
    ({}, False),  # CLI: nothing bound
    ({"HERMES_SESSION_CHAT_TYPE": "dm", "HERMES_SESSION_PLATFORM": "telegram",
      "HERMES_SESSION_USER_ID": "1", "HERMES_SESSION_ACTOR_ID": "1"}, False),
    ({"HERMES_SESSION_CHAT_TYPE": "group", "HERMES_SESSION_PLATFORM": "telegram",
      "HERMES_SESSION_USER_ID": "1", "HERMES_SESSION_ACTOR_ID": "1"}, True),
    ({"HERMES_SESSION_CHAT_TYPE": "thread"}, True),
    ({"HERMES_SESSION_CHAT_TYPE": "dm", "HERMES_SESSION_PLATFORM": "telegram",
      "HERMES_SESSION_ACTOR_ID": "1"}, True),
    ({"HERMES_SESSION_CHAT_TYPE": "dm", "HERMES_SESSION_PLATFORM": "telegram",
      "HERMES_SESSION_USER_ID": "1"}, True),
])
def test_is_shared_chat(env, vals, shared):
    env.update(vals)
    assert security.is_shared_chat() is shared


@pytest.fixture
def hermes(monkeypatch):
    cfg = {"terminal": {"backend": "docker"}, "approvals": {"mode": "smart", "approvers": ["42"]}}
    blocked = {"value": True}
    monkeypatch.setattr(security, "_hermes_config", lambda: cfg)
    fs = types.ModuleType("agent.file_safety")
    fs.get_read_block_error = lambda p: "denied" if blocked["value"] else None
    monkeypatch.setitem(sys.modules, "agent.file_safety", fs)
    return cfg, blocked


def test_problems_clean(hermes):
    store.save([Card(alias="a", holder="h", pan="4242424242424242", exp_month=1, exp_year=2099, cvc="123")])
    assert security.problems({}) == []


def test_problems_each(hermes):
    cfg, blocked = hermes
    store.save([Card(alias="a", holder="h", pan="4242424242424242", exp_month=1, exp_year=2099, cvc="123")])
    cfg["terminal"]["backend"] = "local"
    cfg["plugins"] = {"isolation": "host"}
    blocked["value"] = False
    (paths.dir_path() / paths.KEY).chmod(0o640)
    assert security.problems({}) == ["security.backend_local", "security.not_denied",
                                     "security.loose_modes", "security.not_in_process"]
    assert security.problems({"allow_insecure": True}) == []
    assert len(security.problems({"allow_insecure": "no"})) == 4


def test_warnings(hermes, monkeypatch):
    cfg, _ = hermes
    assert security.warnings() == ["security.warn_browser_exec"]
    cfg["terminal"]["backend"] = "local"
    cfg["approvals"] = {"mode": "off"}
    monkeypatch.setenv("HERMES_YOLO_MODE", "1")
    assert security.warnings() == ["security.warn_browser_exec", "security.warn_execute_code",
                                   "security.warn_approvals_off", "security.warn_yolo",
                                   "security.warn_approvers_any"]


def test_approvals_bypassed(monkeypatch):
    cfg = {"approvals": {"mode": "smart"}}
    monkeypatch.setattr(security, "_hermes_config", lambda: cfg)
    monkeypatch.delenv("HERMES_YOLO_MODE", raising=False)
    assert not security.approvals_bypassed()
    cfg["approvals"]["mode"] = "off"
    assert security.approvals_bypassed()
    cfg["approvals"]["mode"] = "manual"
    monkeypatch.setenv("HERMES_YOLO_MODE", "1")
    assert security.approvals_bypassed()
