import stat

import pytest

from simple_pay import keys, paths, store
from simple_pay.cards import Card


def mode(p):
    return stat.S_IMODE(p.stat().st_mode)


def card(**kw):
    return Card(**{"alias": "personal", "holder": "A B", "pan": "4242424242424242", "exp_month": 12,
                   "exp_year": 2099, "cvc": "123", **kw})


def test_round_trip_and_modes(hermes_home):
    assert store.load() == []
    store.save([card(limits={"EUR": "100"})])
    [c] = store.load()
    assert (c.pan, c.cvc, c.brand, c.limits) == ("4242424242424242", "123", "visa", {"EUR": "100"})
    d = hermes_home / "vault" / "simple-pay"
    assert mode(d) == 0o700
    assert mode(d / "store.key") == mode(d / "cards.json.enc") == 0o600
    assert b"4242" not in (d / "cards.json.enc").read_bytes()


def test_modes_retightened_on_load(hermes_home):
    store.save([card()])
    d = paths.dir_path()
    (d / "cards.json.enc").chmod(0o644)
    d.chmod(0o755)
    store.load()
    assert mode(d) == 0o700 and mode(d / "cards.json.enc") == 0o600


def test_tamper_is_rejected():
    store.save([card()])
    f = paths.file(paths.CARDS)
    blob = bytearray(f.read_bytes())
    blob[-1] ^= 1
    f.write_bytes(bytes(blob))
    with pytest.raises(store.StoreError) as e:
        store.load()
    assert "4242" not in str(e.value)


def test_repr_hides_card_data():
    assert "4242424242424242" not in repr(card()) and "123" not in repr(card())


def test_file_key():
    k = keys.load()
    assert len(k) == 32 and keys.load() == k


def test_missing_key_with_existing_store_is_an_error():
    store.save([card()])
    paths.file(paths.KEY).unlink()
    with pytest.raises(keys.KeyStoreError):
        keys.load()


def test_old_keychain_marker_is_an_error():
    paths.write_private(paths.file(paths.KEYREF), b"keychain\n")
    with pytest.raises(keys.KeyStoreError, match="keychain"):
        keys.load()
