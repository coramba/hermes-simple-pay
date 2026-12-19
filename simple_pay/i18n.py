"""Tiny JSON-catalog translator with per-key fallback to English."""

import json
import os
from functools import cache
from pathlib import Path

LANGS = ("en", "ru", "uk", "de", "sl", "sk", "fr", "it")
_DIR = Path(__file__).parent / "locales"


class Refuse(Exception):
    """A user-facing refusal: i18n key + format vars."""

    def __init__(self, key: str, **vars):
        super().__init__(key)
        self.key, self.vars = key, vars


@cache
def _catalog(lang: str) -> dict[str, str]:
    return json.loads((_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def _norm(value) -> str | None:
    code = str(value or "").strip().lower().replace("_", "-").split("-")[0]
    return code if code in LANGS else None


def _hermes_display_language():
    try:
        from hermes_cli.config import load_config_readonly
        return (load_config_readonly().get("display") or {}).get("language")
    except Exception:
        return None


def resolve_lang(explicit=None, config_lang=None) -> str:
    """explicit > plugin config > HERMES_LANGUAGE > Hermes display.language > en."""
    for value in (explicit, config_lang, os.environ.get("HERMES_LANGUAGE")):
        if code := _norm(value):
            return code
    return _norm(_hermes_display_language()) or "en"


def t(key: str, lang: str | None = None, **vars) -> str:
    lang = _norm(lang) or resolve_lang()
    text = _catalog(lang).get(key) or _catalog("en").get(key, key)
    return text.format(**vars) if vars else text
