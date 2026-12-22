# Changelog

## 0.2.1 (2026-12-22)

- The agent pays the requested amount in one payment. If that's not possible (e.g. the merchant offers no such
  top-up amount), it stops and asks the user, suggesting options, instead of splitting the payment itself.

## 0.2.0 (2026-12-20)

First release listed in the Hermes plugin catalog.

**Payments**
- Pay with a stored card on any checkout page, including card fields inside payment-provider iframes (Stripe,
  Adyen, Braintree…), after one Yes/No confirmation in the chat.
- The prompt shows checks instead of blocking: site, HTTPS, amount, card limit, expiry and duplicates as 🟢 🟡 🔴.
- Trusted, human-like typing; card fields are masked and browser tools are locked while the card is typed;
  card numbers are redacted from every tool result.
- 3-D Secure aware: waits for the bank app and reports the final status.
- Payments are refused without a human answer (YOLO, `approvals.mode: off`, stored grants, unattended runs) and
  in group, channel and thread chats.
- `agent_policy` setting: `relaxed` (default) tells the agent that the user's request authorizes the payment and
  to list doubts in the prompt; `strict` leaves that out.

**Cards and status**
- `hermes simple-pay card add|list|remove|default|limits`, `history`, `doctor`.
- `/simplepay` chat command (Telegram, Webapp, CLI…): status, cards, history and the setup check, masked, in
  private chats only.
- Settings form in the Webapp and Desktop app (Settings → Plugins → simple-pay → Agent settings).
- Webapp and Desktop page with Status, Cards and History. Cards are listed masked; adding, removing and changing
  them there is off unless `webapp_cards` is turned on (see the README caution).

**Other**
- 8 languages: de, en, fr, it, ru, sk, sl, uk.
- AES-256-GCM card store under `<HERMES_HOME>/vault/simple-pay/`, key in a 0600 file next to it.
- CI: lint, tests on Hermes 1.0.4 and 1.0.8, `hermes plugins validate`.
