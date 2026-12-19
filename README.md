<div align="center">

# 💳 simple-pay

**Stored-card payments for [Hermes Agent](https://github.com/NousResearch/hermes-agent): one Yes/No per payment.**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.14](https://img.shields.io/badge/python-3.14-3776AB.svg?logo=python&logoColor=white)
![Hermes Agent plugin](https://img.shields.io/badge/Hermes%20Agent-plugin-8A2BE2.svg)
![Languages](https://img.shields.io/badge/i18n-en%20%C2%B7%20ru%20%C2%B7%20uk%20%C2%B7%20de%20%C2%B7%20sl%20%C2%B7%20sk%20%C2%B7%20fr%20%C2%B7%20it-lightgrey.svg)

</div>

Add a card once from the server CLI. The agent can then pay with it on any checkout page it has open, after you
answer **Yes** to a short confirmation in Telegram, the CLI or any other Hermes channel. 3-D Secure is confirmed in
your banking app as usual.

> [!WARNING]
> **Disclaimer.** This tool is meant to simplify small, everyday payments and deliberately puts convenience
> before security. An AI agent drives a real browser with your real card, and things can go wrong: a wrong
> amount, a wrong or fraudulent recipient, a duplicate payment, a prompt-injected agent, or a compromised host.
> **You use it entirely at your own risk and accept all possible risks. The developer bears no responsibility
> for any losses or damage of any kind.** The software is provided "as is", without warranty (see [LICENSE](LICENSE)).
>
> Use only a card with a small budget and **no overdraft or credit line**, such as a prepaid or virtual card
> topped up with an amount you can afford to lose.

## ⚡ Quick start

**1. Install**

```sh
hermes plugins install https://github.com/coramba/hermes-simple-pay --yes-deps
hermes plugins enable simple-pay
hermes simple-pay doctor
```

`doctor` tells you if anything blocks payments. On a default setup it reports the local terminal backend; see
[Security model](#-security-model) to fix it or accept the risk.

**2. Add your card**

```sh
hermes simple-pay card add
```
```
Card alias (e.g. personal): main
Cardholder name: Jane Doe
Card number: **** **** **** 4242
Expiry MM/YY: **/**
CVC: ***
Per-payment limits, e.g. EUR=100 USD=50 (empty = none): EUR=20
Added VISA •••• 4242 as "main".
```

**3. Ask the agent to pay**

In a private chat with Hermes (Telegram, CLI…):

> Donate 2.50 EUR to Wikimedia with my card.

The agent opens the page and fills in the details, then asks you to confirm:

```
Pay **https://payments.wikimedia.org** 2.50 EUR with MASTERCARD •••• 1234?
Checks:
🟢 Site payments.wikimedia.org matches wikimedia.org
🟢 Secure connection (HTTPS)
🟢 The page shows the same amount: 2.50 EUR
🟢 Within the card limit of 20 EUR
🟢 Card not expired
🟢 No similar payment recently
Agent's description: Wikimedia Foundation — one-time donation
                                              [ Allow once ]   [ Deny ]
```

Check the site in bold, press **Yes**, confirm in your banking app if your bank asks, and the agent reports the
result. 🟡 means something couldn't be checked, 🔴 that a check failed; you can still decide either way.

## ✨ Features

- **Any checkout page**: finds card fields in the page and in payment-provider iframes (Stripe, Adyen, Braintree…)
- **Human-like input**: trusted mouse and keyboard events with natural timing, no scripted value setting
- **Checks, not roadblocks**: site, HTTPS, amount, limit, expiry and duplicates shown as 🟢 🟡 🔴, you decide
- **Card data kept away from the model**: encrypted store, masked inputs, redacted tool results, locked browser
  tools while typing
- **3-D Secure aware**: waits for your bank-app confirmation and reports the final result
- **Payment history** with masked data only
- **8 languages**: en, ru, uk, de, sl, sk, fr, it

**For individual use only.** Payments are refused in group, channel and thread chats.

## 🚀 Install

```sh
hermes -p <profile> plugins install https://github.com/coramba/hermes-simple-pay --yes-deps
hermes -p <profile> plugins enable simple-pay
hermes -p <profile> simple-pay card add      # interactive; digits are echoed as *
hermes -p <profile> simple-pay doctor        # must report no blocking problems
```

Prefer running from a git clone (easy updates)? See [docs/INSTALL-server.md](docs/INSTALL-server.md).

**Requirements:** Hermes Agent with its built-in `browser_exec` browser on the same host (tested with Hermes 1.0.6,
Python 3.14), `plugins.isolation: in_process` (the default), and approvals not turned off.

Cards belong to a profile and are stored encrypted in `<HERMES_HOME>/vault/simple-pay/`.

| Command (`hermes simple-pay …`) | What it does |
|---|---|
| `card add` | Add a card (interactive only) |
| `card list` | List cards, masked |
| `card remove <alias>` / `card default <alias>` | Remove a card / make it the default |
| `card limits <alias> EUR=100 USD=50` | Set per-payment limits (`EUR=` removes one) |
| `key status` / `key migrate --to keychain\|file` | Where the store key lives |
| `history` | Recent payments, masked |
| `doctor` | Check the security setup |

## 🔄 How a payment works

1. The agent fills the non-card fields (address, email…) with `browser_exec`.
2. `simplepay_prepare` reads the real origin from the browser, finds the card fields, reads the page total and runs
   its checks.
3. `simplepay_pay` sends you the Yes/No prompt. On **Yes** the plugin masks the card fields, types the card,
   submits and watches the result.
4. On `awaiting_3ds` you confirm in your banking app; `simplepay_wait` reports the final status.

Each quote is single-use, and every payment is logged with masked data only.

**Limits** are per card, per payment and per currency (`card limits main EUR=100`). They are warnings, not blocks:
over the limit shows 🔴, a currency without a limit 🟡. No currency conversion, no daily totals.

**Agent instructions.** The plugin adds a short section to the agent's system prompt (and its tool descriptions):
your request to pay is the authorization and the Yes/No prompt is the final check, so the agent should not stop
over details it cannot verify (missing recipient details, merchant terms…), but list them in the prompt instead.
If you prefer a more cautious agent, remove the `register_system_prompt_section` call in `__init__.py`.

## 🔒 Security model

- The card store is AES-256-GCM encrypted; the key is a 0600 file next to it, or in the OS keychain
  (`pip install 'hermes-simple-pay[keychain]'`, then `key migrate --to keychain`).
- The store sits under Hermes' read-denied `vault/` dir. A tripwire blocks shell, code, browser and file tools
  whose arguments mention the store. It catches naive attempts only.
- Pay only runs after a human answered the approval prompt. YOLO, `approvals.mode: off`, stored grants and
  unattended runs never count as an answer, so payments are refused there.
- While the card is typed, browser and screenshot tools are blocked. Card inputs are CSS-masked, and every
  Luhn-valid card number is redacted from all tool results.
- **Use `terminal.backend: docker` with an empty `docker_forward_env`.** Pay refuses the `local` backend unless
  `allow_insecure: true`, because the agent's shell could then read the store.

**Residual risk**

- `browser_exec` runs Python on the Hermes host whatever the backend, so a compromised agent could read the
  store through it. The browser's cookies and sessions are exposed the same way.
- `hermes profile create --clone-all` copies `vault/`, card store included, into the new profile.
- "Always"/"session" answers to a payment prompt are stored by Hermes but never match a later payment (each
  rule key is per quote); they only accumulate in the allowlist.

## ⚠️ Known limitations

- CAPTCHAs and bot checks before the card form are not handled: solve them yourself (e.g. in your own browser via
  Hermes' `/browser connect`) or pay manually.
- Success, failure and 3-D Secure are recognised from page text and URLs, so an unusual result page may be
  reported as `unknown` (the agent then looks at the page) or, rarely, misread.
- Card fields in an iframe on the same host but a different port, and unusual custom card widgets, may not be
  found; the agent can pass `field_hints`.
- `simplepay_wait` keeps its timer in memory: after a Hermes restart it only reports the last known status.
- Telegram shows about 500 characters of the approval text; the checks come first, so a long description is cut.
- Expiry with separate month/year `<select>` lists is set via JavaScript (the card number and CVC are always typed).

## ⚙️ Config

Set under `plugins.entries.simple-pay.settings` in `config.yaml`, e.g.
`hermes config set plugins.entries.simple-pay.settings.language de`.

| Key | Default | Meaning |
|---|---|---|
| `language` | Hermes `display.language` | Prompt/status language: en, ru, uk, de, sl, sk, fr, it |
| `outcome_timeout_s` | 60 | How long pay watches for the result after submit |
| `three_ds_timeout_s` | 600 | How long 3-D Secure may take, from submit |
| `wait_call_max_s` | 240 | Longest single `simplepay_wait` call |
| `quote_ttl_s` | 600 | Quote lifetime |
| `duplicate_window_s` | 600 | Same origin + amount + currency within this window is shown as 🔴 duplicate |
| `typing_delay_ms` | `[60, 180]` | Per-key delay range |
| `locked_tools` | browser, vision and preview tools | Tools blocked while the card is being typed |
| `allow_insecure` | false | Allow payments on setups `doctor` reports as insecure |

## 🛠️ Development

Hermes needs Python 3.14 and its own lock file:

```sh
uv venv --python 3.14 .venv
git clone https://github.com/NousResearch/hermes-agent <clone>
cd <clone> && UV_PROJECT_ENVIRONMENT=/path/to/this/repo/.venv uv sync --frozen --python 3.14
```

Use a separate Hermes home, e.g. `HERMES_HOME=$PWD/.hermes-dev`, with this repo symlinked into
`.hermes-dev/plugins/simple-pay`.

Tests (browser tests need Chrome or Chromium; set `CHROME=/path/to/chrome` if it is not on `PATH`):

```sh
.venv/bin/python -m pytest -q
```

## 📄 License

[MIT](LICENSE)

## 🙏 Credits

Written by coramba together with [Claude](https://claude.com/claude-code) (Anthropic), which co-authored the code
and documentation.
