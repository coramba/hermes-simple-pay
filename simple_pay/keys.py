"""32-byte store key in the file store.key (0600) next to the store."""

import os

from . import paths


class KeyStoreError(RuntimeError):
    pass


def load() -> bytes:
    """Return the key, creating it on first use (never when a store already exists)."""
    if paths.file(paths.KEYREF).exists():  # left by older versions that could keep the key in the OS keychain
        raise KeyStoreError("store key is in the OS keychain, which this version no longer reads; "
                            "move it back with simple-pay 0.1.0: hermes simple-pay key migrate --to file")
    f = paths.file(paths.KEY)
    if not f.exists():
        if paths.file(paths.CARDS).exists():
            raise KeyStoreError("store key file is missing; the card store cannot be decrypted")
        paths.write_private(f, os.urandom(32))
    key = f.read_bytes()
    if len(key) != 32:
        raise KeyStoreError("store key file is corrupt")
    return key
