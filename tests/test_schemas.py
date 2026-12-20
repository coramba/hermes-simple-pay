from simple_pay import schemas


def test_policy_only_in_relaxed_mode():
    relaxed, strict = schemas.schemas(True), schemas.schemas(False)
    for name in ("simplepay_prepare", "simplepay_pay"):
        assert relaxed[name]["description"].endswith(schemas.POLICY)
        assert schemas.POLICY not in strict[name]["description"]
    assert relaxed["simplepay_cards"] == strict["simplepay_cards"]
