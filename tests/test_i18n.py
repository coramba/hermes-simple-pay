
from simple_pay import i18n


def test_translation_and_vars():
    assert i18n.t("status.awaiting_3ds", "ru") == "Подтвердите платёж в приложении банка."
    assert "4242" in i18n.t("error.card_expired", "de", card="VISA •••• 4242")


def test_fallback_to_en(monkeypatch):
    real = i18n._catalog
    monkeypatch.setattr(i18n, "_catalog", lambda lang: {} if lang == "ru" else real(lang))
    assert i18n.t("status.succeeded", "ru") == "Payment succeeded."
    assert i18n.t("status.succeeded", "xx") == "Payment succeeded."
    assert i18n.t("no.such.key", "en") == "no.such.key"


def test_resolve_lang(monkeypatch):
    monkeypatch.setattr(i18n, "_hermes_display_language", lambda: "sl")
    assert i18n.resolve_lang("uk-UA", "de") == "uk"
    assert i18n.resolve_lang(None, "de") == "de"
    assert i18n.resolve_lang("xx", None) == "sl"
    monkeypatch.setenv("HERMES_LANGUAGE", "sk")
    assert i18n.resolve_lang() == "sk"
    monkeypatch.setattr(i18n, "_hermes_display_language", lambda: "fr")
    monkeypatch.delenv("HERMES_LANGUAGE")
    assert i18n.resolve_lang() == "en"


def test_catalogs_have_same_keys_and_placeholders():
    import string
    en = i18n._catalog("en")
    fields = lambda s: {f for _, f, _, _ in string.Formatter().parse(s) if f}
    for lang in i18n.LANGS:
        cat = i18n._catalog(lang)
        assert cat.keys() == en.keys(), lang
        for k, v in cat.items():
            assert fields(v) == fields(en[k]), (lang, k)
