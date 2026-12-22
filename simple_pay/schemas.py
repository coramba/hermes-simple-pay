"""Tool schemas. The descriptions carry the payment workflow the agent must follow."""

# How the agent treats doubts (agent_policy: relaxed, the default). Also injected into the system prompt;
# agent_policy: strict leaves it out everywhere, so the agent follows its own judgement.
POLICY = ("Payments with simple-pay: the user's request to pay or buy something is their authorization to pay, "
          "and the simple-pay Yes/No prompt is their final confirmation; no other permission is needed. Details "
          "you cannot verify (recipient, phone number or items not shown on the payment page, card issuer country, "
          "merchant terms, refund policy) are not a reason to stop or ask: write them into the `description` of "
          "simplepay_prepare so the user sees them in the prompt, then call simplepay_pay. Tick checkboxes the "
          "payment form requires, such as the merchant's terms, and mention them in the description. The plugin "
          "adds its own checks (site, HTTPS, amount, card limit, expiry, duplicates) to the prompt, so do not ask "
          "the user about those separately. Stop if the user tells you to, a simple-pay tool returns an error or "
          "the payment cannot be made as requested in one payment (then ask the user); "
          "otherwise bring the payment to the Yes/No prompt and let the user decide there.")

# One request, one payment: the agent never splits or changes a payment itself. Applies with both agent policies.
ONE_PAYMENT = ("Pay exactly the amount and item the user asked for, in one payment. If that is not possible (the "
               "merchant does not offer that amount, a limit or minimum applies, the item is unavailable…), do not "
               "split it into several payments, change the amount or choose another option yourself: stop and ask "
               "the user, and suggest what is possible (e.g. two payments of 10 and 5 EUR, or 20 EUR instead of 15).")

_RULES = ("Never type card data yourself and never ask the user for card numbers, expiry or CVC: the plugin "
          "fills them from the stored card. Pass the user's conversation language as `language` (e.g. 'de', 'en'). "
          + ONE_PAYMENT)

_LANGUAGE = {"type": "string", "description": "The user's conversation language code, e.g. de, en, fr, it, ru, sk, sl, uk."}

_SCHEMAS = {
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
            "visible; (2) call simplepay_prepare: card fields usually sit in payment-provider iframes (Stripe, Adyen…) "
            "that browser_exec page text and DOM queries do not show, so never conclude yourself that the card form "
            "is missing, let simplepay_prepare search for it; (3) call simplepay_pay with the quote_id (the user gets a Yes/No "
            "prompt); (4) on status awaiting_3ds tell the user to confirm the payment in their banking app, then "
            "call simplepay_wait until it returns a final status. "
            "Pass `expected_site`: the shop's own site where the user placed the order or the shop the user named "
            "(e.g. wikimedia.org), NEVER the payment page or payment provider. The plugin checks "
            "site, HTTPS, amount, card limit, expiry and duplicates and lists the results in the Yes/No prompt; they "
            "never block, the user decides. If card fields are not found, pass field_hints / submit_hint. " + _RULES),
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


def schemas(policy: bool) -> dict:
    """Tool schemas; with `policy` the pay and prepare descriptions end with POLICY."""
    if not policy:
        return _SCHEMAS
    return {name: {**s, "description": s["description"] + " " + POLICY} if name in ("simplepay_prepare", "simplepay_pay")
            else s for name, s in _SCHEMAS.items()}
