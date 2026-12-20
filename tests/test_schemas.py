from simple_pay import schemas


def test_policy_only_in_relaxed_mode():
    relaxed, strict = schemas.schemas(True), schemas.schemas(False)
    for name in ("simplepay_prepare", "simplepay_pay"):
        assert relaxed[name]["description"].endswith(schemas.POLICY)
        assert schemas.POLICY not in strict[name]["description"]
    assert relaxed["simplepay_cards"] == strict["simplepay_cards"]


def test_config_schema_matches_defaults():
    from pathlib import Path

    from ruamel.yaml import YAML

    from simple_pay import i18n, tools
    schema = YAML(typ="safe").load(Path(__file__).parent.parent.joinpath("plugin.yaml"))["config_schema"]
    assert {k: v["default"] for k, v in schema.items()} == tools.DEFAULTS
    assert schema["language"]["choices"] == ["auto", *i18n.LANGS]
    assert i18n.resolve_lang(None, "auto") == i18n.resolve_lang()
