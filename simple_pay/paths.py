"""Per-profile store location: <HERMES_HOME>/vault/simple-pay/ (inside Hermes' read-denied vault/)."""

import os
from pathlib import Path

KEY = "store.key"
KEYREF = "store.keyref"  # left by 0.1.0 when its key was moved to the OS keychain
CARDS = "cards.json.enc"
LEDGER = "payments.jsonl"


def hermes_home() -> Path:
    from hermes_constants import get_hermes_home
    return get_hermes_home()


def dir_path() -> Path:
    return hermes_home() / "vault" / "simple-pay"


def store_dir() -> Path:
    """Create the dir if needed and re-tighten modes (backup restore resets them for foreign names)."""
    d = dir_path()
    d.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    d.mkdir(mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    for name in (KEY, KEYREF, CARDS, LEDGER):
        if (d / name).exists():
            os.chmod(d / name, 0o600)
    return d


def file(name: str) -> Path:
    return store_dir() / name


def write_private(path: Path, data: bytes) -> None:
    """Atomic 0600 write: temp file in the same dir, then os.replace."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
