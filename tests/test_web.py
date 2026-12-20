import importlib.util
import json
from pathlib import Path

import pytest

from simple_pay import hooks, ledger, store, web

ROOT = Path(__file__).resolve().parent.parent
PAN = "4242424242424242"
CARD = {"alias": "main", "holder": "Ann", "pan": "4242 4242 4242 4242", "expiry": "12/99", "cvc": "123",
        "limits": "EUR=20"}


def settings(home, **values):
    (home / "config.yaml").write_text(json.dumps({"plugins": {"entries": {"simple-pay": {"settings": values}}}}))


@pytest.fixture
def manage(hermes_home):
    settings(hermes_home, webapp_cards=True)


def test_changes_off_by_default():
    assert web.card_list() == {"ok": True, "cards": [], "manage": False, "agent": "default"}
    r = web.card_add(CARD)
    assert not r["ok"] and "webapp_cards" in r["error"] and store.load() == []


@pytest.mark.parametrize("value", ["yes", "true", 1])
def test_only_real_true_turns_changes_on(hermes_home, value):
    settings(hermes_home, webapp_cards=value)
    assert not web.card_add(CARD)["ok"]


def test_add_list_default_limits_remove(manage):
    assert web.card_add(CARD)["ok"]
    assert web.card_add({**CARD, "alias": "work", "pan": "5555555555554444", "limits": ""})["ok"]
    listing = web.card_list()
    assert listing["manage"] and [c["alias"] for c in listing["cards"]] == ["main", "work"]
    assert PAN not in json.dumps(listing) and "123" not in json.dumps(listing)
    assert listing["cards"][0]["card"] == "VISA •••• 4242" and listing["cards"][0]["limits_raw"] == "EUR=20"

    assert web.card_default("work")["ok"] and store.load()[1].default
    assert web.card_limits("main", "usd=5 GBP=1.5")["ok"]
    assert store.load()[0].limits == {"USD": "5", "GBP": "1.5"}  # replaced, not merged
    assert web.card_remove("work")["ok"]
    [c] = store.load()
    assert c.alias == "main" and c.default


def test_add_reports_every_bad_field_and_saves_nothing(manage):
    web.card_add(CARD)
    r = web.card_add({"alias": "main", "pan": "4242424242424241", "expiry": "13/30", "cvc": "1", "limits": "x"})
    assert not r["ok"] and set(r["errors"]) == {"alias", "pan", "expiry", "limits"}
    assert "4242424242424241" not in json.dumps(r)
    r = web.card_add({**CARD, "alias": "b", "expiry": "01/20", "cvc": "12"})
    assert set(r["errors"]) == {"expiry", "cvc"} and len(store.load()) == 1


def test_unknown_alias(manage):
    r = web.card_remove("nope")
    assert not r["ok"] and "nope" in r["error"]


def test_status_and_history(hermes_home):
    ledger.record("https://shop.test/pay", "9.99", "EUR", "VISA •••• 4242", "succeeded")
    [p] = web.history()["payments"]
    assert (p["site"], p["amount"], p["status"]) == ("shop.test", "9.99", "succeeded")
    s = web.status()
    assert s["ok"] and s["policy"] == s["policy_configured"] == "relaxed" and s["payments"] in ("ok", "refused")


def test_strings_follow_language(hermes_home):
    settings(hermes_home, language="de")
    r = web.strings()
    assert r["lang"] == "de" and r["strings"]["cards"] == "Karten" and "manage_off" in r["strings"]


def test_tripwire_covers_the_routes():
    r = hooks.pre_tool_call("terminal", {"command": "curl http://127.0.0.1:9119/api/plugins/simple-pay/cards"})
    assert r and r["action"] == "block"


def test_router(manage):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    spec = importlib.util.spec_from_file_location("sp_plugin_api", ROOT / "dashboard" / "plugin_api.py")
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    app = FastAPI()
    app.include_router(api.router, prefix="/api/plugins/simple-pay")
    c = TestClient(app)
    r = c.post("/api/plugins/simple-pay/cards", json=CARD).json()
    assert not r["ok"] and store.load() == []  # a change must name the agent the page showed
    assert c.post("/api/plugins/simple-pay/cards", json={**CARD, "agent": "default"}).json()["ok"]
    body = c.get("/api/plugins/simple-pay/cards").text
    assert "VISA •••• 4242" in body and PAN not in body
    assert c.post("/api/plugins/simple-pay/cards/remove", json={"alias": "main", "agent": "default"}).json()["ok"]
    assert c.get("/api/plugins/simple-pay/strings").json()["strings"]["cards"] == "Cards"


def test_agent_from_home(tmp_path, monkeypatch):
    home = tmp_path / "profiles" / "olga"
    home.mkdir(parents=True)
    monkeypatch.setenv("HERMES_HOME", str(home))
    assert web.agent() == "olga" and web.strings()["agent"] == "olga" and web.history()["agent"] == "olga"


def test_change_refused_on_another_agent(manage):
    web.card_add(CARD)
    r = web.card_remove("main", expected="olga")
    assert not r["ok"] and r["agent"] == "default" and "default" in r["error"] and len(store.load()) == 1
    assert web.card_remove("main", expected="default")["ok"]


def test_status_ignores_the_plugin_host_it_runs_in(monkeypatch):
    # A secondary agent's page backend runs in Hermes' plugin host; its payments do not.
    monkeypatch.setenv("HERMES_PLUGIN_HOST_PROCESS", "1")
    assert "security.not_in_process" in web.security.problems()
    assert web.t("security.not_in_process", "en") not in web.status()["problems"]
