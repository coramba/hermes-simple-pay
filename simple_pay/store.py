"""Encrypted card store: whole file AES-256-GCM, 12-byte random nonce prefix, atomic 0600 writes."""

import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import keys, paths
from .cards import Card

_AAD = b"simple-pay/cards/v1"


class StoreError(RuntimeError):
    pass


def load() -> list[Card]:
    f = paths.file(paths.CARDS)
    if not f.exists():
        return []
    blob = f.read_bytes()
    try:
        raw = AESGCM(keys.load()).decrypt(blob[:12], blob[12:], _AAD)
    except (InvalidTag, ValueError):
        raise StoreError("card store failed the integrity check (tampered or wrong key)") from None
    return [Card(**d) for d in json.loads(raw)]


def save(cards: list[Card]) -> None:
    nonce = os.urandom(12)
    raw = json.dumps([c.to_dict() for c in cards]).encode()
    paths.write_private(paths.file(paths.CARDS), nonce + AESGCM(keys.load()).encrypt(nonce, raw, _AAD))
