import argparse

import pytest

from simple_pay import cli, ledger, store


def run(*argv):
    p = argparse.ArgumentParser()
    cli.setup(p)
    return cli.handle(p.parse_args(argv))


@pytest.fixture
def tty(monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)

    def feed(inputs, secrets):
        inputs, secrets = iter(inputs), iter(secrets)
        monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
        monkeypatch.setattr(cli, "_masked", lambda prompt="": next(secrets))
    return feed


def test_card_add_list_default_limits_remove(tty, capsys):
    tty(["personal", "Ann Smith", "EUR=100 usd=50"], ["4242 4242 4242 4242", "12/99", "123"])
    assert run("card", "add") == 0
    tty(["work", "Ann Smith", ""], ["5555-5555-5555-4444", "01/2099", "999"])
    assert run("card", "add") == 0
    out = capsys.readouterr().out
    assert "VISA •••• 4242" in out and "4242424242424242" not in out and "123" not in out
    a, b = store.load()
    assert a.default and not b.default and a.limits == {"EUR": "100", "USD": "50"} and b.limits == {}

    assert run("card", "default", "work") == 0
    assert run("card", "limits", "personal", "EUR=", "GBP=20.5") == 0
    a, b = store.load()
    assert b.default and not a.default and a.limits == {"USD": "50", "GBP": "20.5"}

    run("card", "list")
    out = capsys.readouterr().out
    assert "MASTERCARD •••• 4444" in out and "5555555555554444" not in out

    assert run("card", "remove", "work") == 0
    [a] = store.load()
    assert a.alias == "personal" and a.default


def test_card_add_reasks_bad_input(tty, capsys):
    tty(["", "x", "h", "20", "EUR=20"], ["4242424242424241", "4242424242424242", "13/30", "01/20", "12/99", "12", "123"])
    assert run("card", "add") == 0
    err = capsys.readouterr().err
    for key in ("error.alias_empty", "error.invalid_pan", "error.invalid_expiry", "error.card_expired",
                "error.invalid_cvc", "error.invalid_limits"):
        assert cli.t(key, n=3, card="VISA •••• 4242") in err
    assert "4242424242424241" not in err
    [c] = store.load()
    assert (c.alias, c.exp_month, c.exp_year, c.cvc, c.limits) == ("x", 12, 2099, "123", {"EUR": "20"})


def test_card_add_requires_tty(monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert run("card", "add") == 1


def test_unknown_alias_and_history(capsys):
    assert run("card", "remove", "nope") == 1
    ledger.record("https://shop.test", "9.99", "EUR", "VISA •••• 4242", "succeeded")
    assert run("history", "-n", "5") == 0
    assert "https://shop.test  9.99 EUR  VISA •••• 4242  succeeded" in capsys.readouterr().out


def test_key_status(capsys):
    assert run("key", "status") == 0
    assert "file" in capsys.readouterr().out


@pytest.mark.parametrize("allowed,code,text", [(False, 1, "refused"), (True, 0, "allow_insecure is on")])
def test_doctor_honours_allow_insecure(monkeypatch, capsys, allowed, code, text):
    monkeypatch.setattr(cli.security, "problems", lambda cfg=None: ["security.backend_local"])
    monkeypatch.setattr(cli.security, "warnings", lambda: [])
    monkeypatch.setattr(cli.security, "plugin_settings", lambda: {"allow_insecure": allowed})
    assert run("doctor") == code
    assert text in capsys.readouterr().out
