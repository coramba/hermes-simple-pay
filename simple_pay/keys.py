"""32-byte store key: file store.key (0600, default) or the OS keychain via optional `keyring`."""

import base64
import os

from . import paths

SERVICE = "hermes-simple-pay"


class KeyStoreError(RuntimeError):
    pass


def _keyring():
    try:
        import keyring
    except ImportError:
        raise KeyStoreError("keyring is not installed: pip install 'hermes-simple-pay[keychain]'") from None
    return keyring


def _user() -> str:
    return str(paths.hermes_home())


def backend() -> str:
    return "keychain" if paths.file(paths.KEYREF).exists() else "file"


def status() -> dict:
    b = backend()
    present = paths.file(paths.KEY).exists() if b == "file" else bool(_keyring().get_password(SERVICE, _user()))
    return {"backend": b, "present": present}


def load() -> bytes:
    """Return the key, creating a file key on first use (never when a store already exists)."""
    if backend() == "keychain":
        value = _keyring().get_password(SERVICE, _user())
        if not value:
            raise KeyStoreError("store key is missing from the OS keychain")
        return base64.b64decode(value)
    f = paths.file(paths.KEY)
    if not f.exists():
        if paths.file(paths.CARDS).exists():
            raise KeyStoreError("store key file is missing; the card store cannot be decrypted")
        paths.write_private(f, os.urandom(32))
    key = f.read_bytes()
    if len(key) != 32:
        raise KeyStoreError("store key file is corrupt")
    return key


def migrate(to: str) -> None:
    if to not in ("keychain", "file"):
        raise ValueError(to)
    if to == backend():
        return
    key = load()
    if to == "keychain":
        kr = _keyring()
        kr.set_password(SERVICE, _user(), base64.b64encode(key).decode())
        if kr.get_password(SERVICE, _user()) != base64.b64encode(key).decode():
            raise KeyStoreError("keychain did not keep the key")
        paths.write_private(paths.file(paths.KEYREF), b"keychain\n")
        paths.file(paths.KEY).unlink()
    else:
        paths.write_private(paths.file(paths.KEY), key)
        paths.file(paths.KEYREF).unlink()
        try:
            _keyring().delete_password(SERVICE, _user())
        except Exception:
            pass
