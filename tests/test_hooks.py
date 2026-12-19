from decimal import Decimal

import pytest

from simple_pay import hooks, paths, quotes, security


@pytest.fixture
def ok_env(monkeypatch):
    state = {"problems": [], "shared": False, "bypass": False}
    monkeypatch.setattr(security, "problems", lambda cfg=None: state["problems"])
    monkeypatch.setattr(security, "is_shared_chat", lambda: state["shared"])
    monkeypatch.setattr(hooks, "_bypass", lambda: state["bypass"])
    quotes.unlock()
    return state


def make(**kw):
    args = dict(origin="https://shop.test", amount=Decimal("12.50"), currency="EUR", merchant="Shop **evil.test**",
                description="Socks " * 30, card_id="card_1", card_label="VISA •••• 4242", field_hints={},
                submit_hint=None, lang="en")
    return quotes.new(600, **args | kw)


def pay_call(q, call_id="c1"):
    return hooks.pre_tool_call("simplepay_pay", {"quote_id": q.id}, tool_call_id=call_id, task_id="t")


def test_approve_message(ok_env):
    q = make(checks=[("ok", "check.https_ok", {}), ("warn", "check.no_limit", {"currency": "EUR"}),
                     ("fail", "check.amount_mismatch", {"amount": Decimal("12.50"), "currency": "EUR",
                                                        "agent_amount": "10 EUR"})])
    r = pay_call(q)
    assert r["action"] == "approve" and r["rule_key"] == f"simplepay:{q.id}"
    lines = r["message"].split("\n")
    assert lines[0] == "Pay **https://shop.test** 12.50 EUR with VISA •••• 4242?"
    assert lines[1:5] == ["Checks:", "🟢 Secure connection (HTTPS)", "🟡 No card limit set for EUR",
                          "🔴 The page shows 12.50 EUR, but the agent said 10 EUR"]
    assert lines[5].startswith("Agent's description: Shop evil.test — Socks") and "**" not in lines[5]
    assert len(lines[5]) <= len("Agent's description: ") + 60
    assert q.state == "pending" and q.tool_call_id == "c1"


def test_block_unknown_expired_consumed(ok_env):
    assert "Unknown quote" in hooks.pre_tool_call("simplepay_pay", {"quote_id": "q_x"})["message"]
    q = make()
    q.expires = 0
    assert "expired" in pay_call(q)["message"]
    q = make()
    quotes.consume(q.id)
    assert "already used" in pay_call(q)["message"]


@pytest.mark.parametrize("key,value,text", [
    ("problems", ["security.backend_local"], "Terminal backend is local"),
    ("shared", True, "private chat"),
    ("bypass", True, "YOLO"),
])
def test_block_unsafe(ok_env, key, value, text):
    ok_env[key] = value
    q = make()
    r = pay_call(q)
    assert r["action"] == "block" and text in r["message"]
    assert q.state == "new"


def test_lock_blocks_listed_tools(ok_env):
    assert hooks.pre_tool_call("browser_exec", {"code": "x"}) is None
    quotes.lock(30)
    assert hooks.pre_tool_call("browser_exec", {"code": "x"})["action"] == "block"
    assert hooks.pre_tool_call("vision_analyze", {})["action"] == "block"
    assert hooks.pre_tool_call("web_search", {"query": "x"}) is None
    quotes.unlock()


@pytest.mark.parametrize("tool,args", [
    ("terminal", {"command": "cat ~/.hermes/vault/simple-pay/cards.json.enc"}),
    ("execute_code", {"code": "open('store.key')"}),
    ("browser_exec", {"code": ["x", {"y": "open(h + '/vault/simple-pay/x')"}]}),
    ("read_file", {"path": "PAYMENTS.JSONL"}),
])
def test_tripwire(ok_env, tool, args):
    assert hooks.pre_tool_call(tool, args)["action"] == "block"


def test_tripwire_store_dir_and_scope(ok_env):
    assert hooks.pre_tool_call("search_files", {"path": str(paths.dir_path().parent)}) is None
    assert hooks.pre_tool_call("web_search", {"query": "simple-pay"}) is None
    # the plugin repo itself stays reachable (test/feedback loop)
    assert hooks.pre_tool_call("terminal", {"command": "cd ~/hermes-simple-pay && git push"}) is None


def test_post_approval_response(ok_env):
    q = make()
    pay_call(q, "c1")
    hooks.post_approval_response(pattern_key=f"plugin_rule:simplepay:{q.id}", choice="deny", tool_call_id="c1")
    hooks.post_approval_response(pattern_key=f"plugin_rule:simplepay:{q.id}", choice="timeout", tool_call_id="c1")
    hooks.post_approval_response(pattern_key=f"plugin_rule:other:{q.id}", choice="once", tool_call_id="c1")
    hooks.post_approval_response(pattern_key=f"plugin_rule:simplepay:{q.id}", choice="once", tool_call_id="c2")
    assert q.state == "pending"
    hooks.post_approval_response(pattern_key=f"plugin_rule:simplepay:{q.id}", choice="session", tool_call_id="c1")
    assert q.state == "approved"


def test_approval_needs_pending(ok_env):
    q = make()
    hooks.post_approval_response(pattern_key=f"plugin_rule:simplepay:{q.id}", choice="once")
    assert q.state == "new"


@pytest.mark.parametrize("text,out", [
    ("pan 4242424242424242 ok", "pan [card redacted] ok"),
    ("4242 4242 4242 4242", "[card redacted]"),
    ('{"v": "4000-0000-0000-3220"}', '{"v": "[card redacted]"}'),
    ("amex 378282246310005.", "amex [card redacted]."),
])
def test_redaction(text, out):
    assert hooks.transform_tool_result(result=text, tool_name="x") == out


@pytest.mark.parametrize("text", ["order 4242424242424241", "ts 1734567890123", "12345678901234567890123", "4242  4242 4242 4242"])
def test_redaction_leaves_other_digits(text):
    assert hooks.transform_tool_result(result=text) is None


def test_redaction_ignores_non_str():
    assert hooks.transform_tool_result(result={"_multimodal": True}) is None
