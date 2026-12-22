<div align="center">

# 💳 simple-pay

**Stored-card payments for [Hermes Agent](https://github.com/NousResearch/hermes-agent): one Yes/No per payment.**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![CI](https://github.com/coramba/hermes-simple-pay/actions/workflows/ci.yml/badge.svg)](https://github.com/coramba/hermes-simple-pay/actions/workflows/ci.yml)
![Python 3.14](https://img.shields.io/badge/python-3.14-3776AB.svg?logo=python&logoColor=white)
![Hermes Agent plugin](https://img.shields.io/badge/Hermes%20Agent-plugin-8A2BE2.svg)
![Languages](https://img.shields.io/badge/i18n-de%20%C2%B7%20en%20%C2%B7%20fr%20%C2%B7%20it%20%C2%B7%20ru%20%C2%B7%20sk%20%C2%B7%20sl%20%C2%B7%20uk-lightgrey.svg)

</div>

Let your Hermes agent pay for small things for you. Ask it to top up your phone, buy a road vignette or make a
donation: it finds the checkout, fills it in and asks you one quick **Yes/No** in your chat before charging your
card. Nothing is paid without your Yes, and your bank's own confirmation still applies.

You save your card once. It stays encrypted on your own Hermes server, and the plugin is designed to keep the number out of the agent's sight.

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

In a private chat with Hermes (WhatsApp, Telegram, CLI…):

> Donate 2.50 EUR to Wikimedia with my card.

> Buy me a 10-day Austrian e-vignette for licence plate AB123CD, starting tomorrow.

The agent opens the page and fills in the details. You then get a Yes/No message with the site, the amount, the
card and a list of checks (🟢 ok, 🟡 couldn't check, 🔴 failed). Press **Yes**, confirm in your banking app if your
bank asks, and the agent reports the result.

## ✨ Features

- **Any checkout page**: finds card fields in the page and in payment-provider iframes (Stripe, Adyen, Braintree…)
- **Human-like input**: trusted mouse and keyboard events with natural timing, no scripted value setting
- **Checks, not roadblocks**: site, HTTPS, amount, limit, expiry and duplicates shown as 🟢 🟡 🔴, you decide
- **Card data kept away from the model**: encrypted store, masked inputs, redacted tool results, locked browser
  tools while typing
- **3-D Secure aware**: waits for your bank-app confirmation and reports the final result
- **Payment history** with masked data only
- **8 languages**: de, en, fr, it, ru, sk, sl, uk

**For individual use only.** Payments are refused in group, channel and thread chats.

## 📸 Screenshots

| The Yes/No prompt with its checks | Adding a card on the server |
|---|---|
| ![Approval prompt in the Webapp with six green checks](docs/screenshots/04-approval-prompt.png) | ![hermes simple-pay card add with masked input](docs/screenshots/01-card-add-terminal.png) |
| **Status page** (Webapp/Desktop) | **Cards page**, changes locked by default |
| ![simple-pay status page: version, policy, payments allowed](docs/screenshots/02-webapp-status.png) | ![simple-pay cards page with the locked-changes warning](docs/screenshots/03-webapp-cards-locked.png) |

## 🚀 Install

```sh
hermes -p <profile> plugins install https://github.com/coramba/hermes-simple-pay --yes-deps
hermes -p <profile> plugins enable simple-pay
hermes -p <profile> simple-pay card add      # interactive; digits are echoed as *
hermes -p <profile> simple-pay doctor        # must report no blocking problems
```

Prefer running from a git clone (easy updates)? See [docs/INSTALL-server.md](docs/INSTALL-server.md).

**Requirements:** Hermes Agent with its built-in `browser_exec` browser on the same host (Hermes 1.0.4 or newer; CI tests 1.0.4 and 1.0.8,
Python 3.14), `plugins.isolation: in_process` (the default), and approvals not turned off.

Cards belong to a profile and are stored encrypted in `<HERMES_HOME>/vault/simple-pay/`.

| Command (`hermes simple-pay …`) | What it does |
|---|---|
| `card add` | Add a card (interactive only) |
| `card list` | List cards, masked |
| `card remove <alias>` / `card default <alias>` | Remove a card / make it the default |
| `card limits <alias> EUR=100 USD=50` | Set per-payment limits (`EUR=` removes one) |
| `history` | Recent payments, masked |
| `doctor` | Check the security setup |

In any chat (Telegram, Webapp, CLI…), `/simplepay` shows the plugin status without making a payment: version and
commit, agent policy (and whether a changed setting still needs a reload), language, cards, last payment and the
`doctor` summary. `/simplepay cards`, `/simplepay history` and `/simplepay doctor` list cards and recent payments
(masked) and the full setup check; `/simplepay help` lists them. It answers in private chats only.

**Webapp and Desktop page.** Turn simple-pay on in **Capabilities → Plugins** (Hermes ships a plugin's page
switched off, also after an update), then open **Settings → Plugins → simple-pay**: *Status*, *Cards* and
*History*, plus the settings form as *Agent settings*. The page works on the agent of the chat you have open and
names it at the top; open a chat with another agent to switch. It lists cards masked; adding, removing and
changing cards there is **off by default** (`webapp_cards`).

> [!CAUTION]
> **Turning on `webapp_cards` makes your card less safe.** With it off, the card number is only ever typed into
> the server's terminal. With it on, it is typed into a web page and sent from your browser to the server:
> - **Desktop plugins are not sandboxed.** Every other installed Webapp/Desktop plugin runs with full access to
>   this page, so a malicious or compromised one could steal the card number as you type it.
> - **Browser extensions** can do the same, and keyloggers on your computer always can.
> - **Plain HTTP** sends the number unencrypted. Open the Webapp only over HTTPS, a VPN such as Tailscale, or
>   on localhost.
> - **Anyone who can sign in to the Webapp** can add, remove and change cards and see the payment history.
>
> Turn it on only if you trust every installed plugin and extension and everyone who can sign in, and turn it
> off again when you are done. The safest way to add a card is still `hermes simple-pay card add` on the server.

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

**Agent instructions.** By default (`agent_policy: relaxed`) the plugin adds a short section to the agent's system
prompt and tool descriptions: your request to pay starts the payment and the Yes/No prompt is your final decision,
so the agent lists details it cannot verify (missing recipient details, merchant terms…) in the prompt instead of
stopping to ask. Set `agent_policy: strict` to leave this out; the agent then uses its own judgement and may stop
or ask more often. Restart Hermes after changing it. With either setting, the agent pays what you asked in one
payment: if that's not possible (the merchant has no such amount, a limit applies…), it stops and asks you,
suggesting options such as two smaller payments, instead of splitting or changing the payment itself.

## 🔒 Security model

- The card store is AES-256-GCM encrypted; the key is a 0600 file next to it.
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
- With `webapp_cards: true` the card number passes through the browser, where other Desktop plugins and browser
  extensions can read it (see the caution under [Install](#-install)).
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

Edit them in the Webapp or Desktop app (**Settings → Plugins → simple-pay**, or the gear on the plugin's row in
**Capabilities → Plugins**), with `hermes plugins config simple-pay`, or directly under
`plugins.entries.simple-pay.settings` in `config.yaml`, e.g.
`hermes config set plugins.entries.simple-pay.settings.language de`.

| Key | Default | Meaning |
|---|---|---|
| `language` | auto | Prompt/status language: de, en, fr, it, ru, sk, sl, uk; `auto` = Hermes `display.language` |
| `outcome_timeout_s` | 60 | How long pay watches for the result after submit |
| `three_ds_timeout_s` | 600 | How long 3-D Secure may take, from submit |
| `wait_call_max_s` | 240 | Longest single `simplepay_wait` call |
| `quote_ttl_s` | 600 | Quote lifetime |
| `duplicate_window_s` | 600 | Same origin + amount + currency within this window is shown as 🔴 duplicate |
| `typing_delay_ms` | `[60, 180]` | Per-key delay range |
| `locked_tools` | browser, vision and preview tools | Tools blocked while the card is being typed |
| `allow_insecure` | false | Allow payments on setups `doctor` reports as insecure |
| `webapp_cards` | false | Allow adding, removing and changing cards on the Webapp/Desktop page (it always lists them) |
| `agent_policy` | relaxed | `strict`: don't tell the agent to put doubts in the prompt instead of asking |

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
