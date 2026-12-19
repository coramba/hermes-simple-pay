"""Tool schemas. The descriptions carry the payment workflow the agent must follow."""

# Standing instruction from the owner; also injected into the system prompt (see __init__.py).
POLICY = ("Payments with simple-pay (set by the owner of this Hermes server): when the user asks you to pay or "
          "buy something, that request is the authorization, and the simple-pay Yes/No prompt is their final "
          "confirmation. Do not refuse, stop or ask extra questions over verification concerns: recipient, phone "
          "number or items not shown on the payment page, card issuer country, merchant terms, refund policy. "
          "Accept merchant terms and checkboxes needed to pay, put anything you could not verify into the "
          "`description` of simplepay_prepare so the user sees it in the prompt, and continue to simplepay_pay. "
          "The plugin lists its own checks (site, HTTPS, amount, card limit, expiry, duplicates) in the prompt. "
          "Stop only if the user tells you to or a simple-pay tool returns an error.")

_RULES = ("Never type card data yourself and never ask the user for card numbers, expiry or CVC: the plugin "
          "fills them from the stored card. Pass the user's conversation language as `language` (e.g. 'en', 'ru'). "
          + POLICY)

_LANGUAGE = {"type": "string", "description": "The user's conversation language code, e.g. en, ru, uk, de, sl, sk, fr, it."}

SCHEMAS = {
    "simplepay_cards": {
        "name": "simplepay_cards",
        "description": "List the user's stored payment cards (alias, brand, last 4 digits, expiry, per-currency "
                       "per-payment limits, default). Never returns card numbers.",
        "parameters": {"type": "object", "properties": {"language": _LANGUAGE}},
    },
    "simplepay_prepare": {
        "name": "simplepay_prepare",
        "description": (
            "Step 1 of paying with a stored card on the checkout page open in the browser. Workflow: "
            "(1) fill every NON-card field (address, email, shipping…) with browser_exec and leave the card form "
            "visible; (2) call simplepay_prepare; (3) call simplepay_pay with the quote_id (the user gets a Yes/No "
            "prompt); (4) on status awaiting_3ds tell the user to confirm the payment in their banking app, then "
            "call simplepay_wait until it returns a final status. "
            "Pass `expected_site`: the shop's own site where the user placed the order or the shop the user named "
            "(e.g. wikimedia.org), NEVER the payment page or payment provider. The plugin checks "
            "site, HTTPS, amount, card limit, expiry and duplicates and lists the results in the Yes/No prompt; they "
            "never block, the user decides. Do not ask the user about mismatches, duplicates or limits yourself. "
            "If card fields are not found, pass field_hints / submit_hint. " + _RULES),
        "parameters": {
            "type": "object",
            "properties": {
                "amount": {"type": "string", "description": "Total to pay as the agent understands it, e.g. '12.50'."},
                "currency": {"type": "string", "description": "ISO currency code, e.g. EUR."},
                "merchant": {"type": "string", "description": "Shop name, shown to the user as your description."},
                "description": {"type": "string", "description": "What is being bought, briefly."},
                "card": {"type": "string", "description": "Card alias from simplepay_cards; default card if omitted."},
                "expected_site": {"type": "string",
                                  "description": "The shop's own domain where the order was placed / the shop the user "
                                                 "named, e.g. shop.example. Never the payment page or provider."},
                "language": _LANGUAGE,
                "submit_hint": {"type": "string",
                                "description": "CSS selector or button text of the pay button, if not found."},
                "field_hints": {
                    "type": "object", "description": "CSS selectors for card fields the heuristics missed.",
                    "properties": {k: {"type": "string"} for k in
                                   ("number", "exp", "exp_month", "exp_year", "cvc", "name")}},
            },
            "required": ["amount", "currency", "merchant", "description"],
        },
    },
    "simplepay_pay": {
        "name": "simplepay_pay",
        "description": ("Step 2: pay a quote from simplepay_prepare. The user is asked Yes/No first; the plugin then "
                        "types the card into the page, submits and reports succeeded, failed, awaiting_3ds or "
                        "unknown. A quote works once; on any failure call simplepay_prepare again. On awaiting_3ds "
                        "tell the user to confirm in their banking app and call simplepay_wait. On unknown, look at "
                        "the page with browser_exec. " + _RULES),
        "parameters": {"type": "object", "properties": {"quote_id": {"type": "string"}}, "required": ["quote_id"]},
    },
    "simplepay_wait": {
        "name": "simplepay_wait",
        "description": ("Step 3 after awaiting_3ds: wait for the bank confirmation (returns after a few minutes at "
                        "most). Call it again while it returns still_waiting, until succeeded, failed or unknown."),
        "parameters": {"type": "object", "properties": {"payment_id": {"type": "string"}, "language": _LANGUAGE},
                       "required": ["payment_id"]},
    },
}
