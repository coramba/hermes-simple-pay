# simple-pay — stored-card payments for Hermes Agent

A [Hermes Agent](https://github.com/NousResearch/hermes-agent) plugin. Add a card once from the server CLI;
the agent can then pay with it on any checkout page it has open, after a Yes/No confirmation from you for each
payment. You confirm 3-D Secure in your banking app. It is built so that card data stays out of the model, the
logs and screenshots, within the limits described under [Security model](#security-model).

**For individual use only.** Payments are refused in group, channel and thread chats.

> [!WARNING]
> **Disclaimer.** This tool is meant to simplify small, everyday payments and deliberately puts convenience
> before security. An AI agent drives a real browser with your real card, and things can go wrong: a wrong
> amount, a wrong or fraudulent recipient, a duplicate payment, a prompt-injected agent, or a compromised host.
> **You use it entirely at your own risk and accept all possible risks. The developer bears no responsibility
> for any losses or damage of any kind.** The software is provided "as is", without warranty (see [LICENSE](LICENSE)).
>
> Use only a card with a small budget and **no overdraft or credit line**, such as a prepaid or virtual card
> topped up with an amount you can afford to lose.

## Install

```sh
hermes -p <profile> plugins install https://github.com/coramba/hermes-simple-pay --yes-deps
hermes -p <profile> plugins enable simple-pay
hermes -p <profile> simple-pay card add      # interactive; digits are echoed as *
hermes -p <profile> simple-pay doctor        # must report no blocking problems
```

To run it from a git clone (handy for updates and testing), see [docs/INSTALL-server.md](docs/INSTALL-server.md).

Requirements: Hermes Agent with its built-in `browser_exec` browser on the same host (tested with Hermes 1.0.6,
Python 3.14), `plugins.isolation: in_process` (the default), and approvals not turned off.

Cards belong to a profile: they are stored encrypted in `<HERMES_HOME>/vault/simple-pay/`.

Other commands: `card list | remove <alias> | default <alias> | limits <alias> EUR=100 USD=50`,
`key status | migrate --to keychain|file`, `history`, `doctor`.

## Limits

Each card has a per-payment maximum per currency (`card limits main EUR=100`). Limits are warnings, not blocks: an
amount over the limit is shown as 🔴 in the prompt, a currency with no limit as 🟡. There is no currency conversion
and there are no daily or cumulative limits.

## How a payment works

1. The agent fills the non-card fields (address, email…) with `browser_exec`.
2. `simplepay_prepare` reads the real origin from the browser, finds the card fields (also in PSP iframes),
   reads the page total and runs its checks: site against the agent's `expected_site`, HTTPS, page amount vs. the
   agent's, card limit, card expiry and recent duplicates. The checks never block; you decide.
3. `simplepay_pay` shows you the prompt: **origin** in bold, amount, card (`VISA •••• 4242`), the agent's
   description and the checks, one per line: 🟢 passed, 🟡 could not be checked, 🔴 failed. On Yes the plugin masks the fields, types the card with trusted, human-like
   mouse and keyboard events, submits and watches the result.
4. On `awaiting_3ds` you confirm in your banking app; `simplepay_wait` reports the final status.

Each quote is single-use. Every payment is logged with masked data only (`hermes simple-pay history`).

**Agent instructions.** The plugin adds a short section to the agent's system prompt (and its tool descriptions):
your request to pay is the authorization and the Yes/No prompt is the final check, so the agent should not stop
over details it cannot verify (missing recipient details, merchant terms…), but list them in the prompt instead.
If you prefer a more cautious agent, remove the `register_system_prompt_section` call in `__init__.py`.

## Security model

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

Residual risk:
- `browser_exec` runs Python on the Hermes host whatever the backend, so a compromised agent could read the
  store through it. The browser's cookies and sessions are exposed the same way.
- `hermes profile create --clone-all` copies `vault/`, card store included, into the new profile.
- "always"/"session" answers to a payment prompt are stored by Hermes but never match a later payment (each
  rule key is per quote); they only accumulate in the allowlist.

## Known limitations

- CAPTCHAs and bot checks before the card form are not handled: solve them yourself (e.g. in your own browser via
  Hermes' `/browser connect`) or pay manually.
- Success, failure and 3-D Secure are recognised from page text and URLs, so an unusual result page may be
  reported as `unknown` (the agent then looks at the page) or, rarely, misread.
- Card fields in an iframe on the same host but a different port, and unusual custom card widgets, may not be
  found; the agent can pass `field_hints`.
- `simplepay_wait` keeps its timer in memory: after a Hermes restart it only reports the last known status.
- Telegram shows about 500 characters of the approval text; the checks come first, so a long description is cut.
- Expiry with separate month/year `<select>` lists is set via JavaScript (the card number and CVC are always typed).

## Config

Set under `plugins.entries.simple-pay.settings` in `config.yaml`.

| Key | Default | Meaning |
|---|---|---|
| `language` | Hermes `display.language` | Prompt/status language: en, ru, uk, de, sl, sk |
| `outcome_timeout_s` | 60 | How long pay watches for the result after submit |
| `three_ds_timeout_s` | 600 | How long 3-D Secure may take, from submit |
| `wait_call_max_s` | 240 | Longest single `simplepay_wait` call |
| `quote_ttl_s` | 600 | Quote lifetime |
| `duplicate_window_s` | 600 | Same origin + amount + currency within this window is shown as 🔴 duplicate |
| `typing_delay_ms` | `[60, 180]` | Per-key delay range |
| `locked_tools` | browser, vision and preview tools | Tools blocked while the card is being typed |
| `allow_insecure` | false | Allow payments on setups `doctor` reports as insecure |

## Development

Hermes needs Python 3.14 and its own lock file:

```sh
uv venv --python 3.14 .venv
git clone https://github.com/NousResearch/hermes-agent <clone>
cd <clone> && UV_PROJECT_ENVIRONMENT=/path/to/this/repo/.venv uv sync --frozen --python 3.14
```

Use a separate Hermes home, e.g. `HERMES_HOME=$PWD/.hermes-dev`, with this repo symlinked into
`.hermes-dev/plugins/simple-pay`.

Tests (browser tests need Chrome; set `CHROME=/path/to/chrome` if it is not on `PATH`):

```sh
.venv/bin/python -m pytest -q
```

## License

MIT

## Credits

Written by coramba together with [Claude](https://claude.com/claude-code) (Anthropic), which co-authored the code
and documentation.
