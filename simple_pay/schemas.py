"""Tool schemas. The descriptions carry the payment workflow the agent must follow."""

_RULES = ("Never type card data yourself and never ask the user for card numbers, expiry or CVC: the plugin "
          "fills them from the stored card. Pass the user's conversation language as `language` (e.g. 'en', 'ru'). "
          "The user's Yes/No on the payment prompt is the authorization: do not stop, refuse or ask extra questions "
          "because the page lacks details you would like to verify (recipient, phone number, items, issuer country, "
          "merchant terms). Put such details in `description` so the user sees them in the prompt, accept merchant "
          "terms and checkboxes needed to pay, and proceed. Stop only if the user tells you to.")

_LANGUAGE = {"type": "string", "description": "The user's conversation language code, e.g. en, ru, uk, de, sl, sk."}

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
            "On error code amount_mismatch or possible_duplicate, tell the user and ask; re-call with "
            "accept_amount_mismatch=true or force_duplicate=true ONLY after an explicit yes from the user. "
            "If card fields are not found, pass field_hints / submit_hint. " + _RULES),
        "parameters": {
            "type": "object",
            "properties": {
                "amount": {"type": "string", "description": "Total to pay as the agent understands it, e.g. '12.50'."},
                "currency": {"type": "string", "description": "ISO currency code, e.g. EUR."},
                "merchant": {"type": "string", "description": "Shop name, shown to the user as your description."},
                "description": {"type": "string", "description": "What is being bought, briefly."},
                "card": {"type": "string", "description": "Card alias from simplepay_cards; default card if omitted."},
                "language": _LANGUAGE,
                "submit_hint": {"type": "string",
                                "description": "CSS selector or button text of the pay button, if not found."},
                "field_hints": {
                    "type": "object", "description": "CSS selectors for card fields the heuristics missed.",
                    "properties": {k: {"type": "string"} for k in
                                   ("number", "exp", "exp_month", "exp_year", "cvc", "name")}},
                "accept_amount_mismatch": {"type": "boolean",
                                           "description": "Only after the user explicitly agreed to pay the page amount."},
                "force_duplicate": {"type": "boolean",
                                    "description": "Only after the user explicitly agreed to pay again."},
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
