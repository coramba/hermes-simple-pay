# Installing simple-pay from a git clone

Running the plugin from a clone makes updating a `git pull`. Read the disclaimer in the [README](../README.md)
first. Use only a card with a small budget and no overdraft.

Placeholders:

```sh
REPO=~/hermes-simple-pay     # where you clone it
HERMES="hermes"              # or: HERMES="hermes -p <profile>" for a named profile
```

## 1. Clone and link

```sh
git clone https://github.com/coramba/hermes-simple-pay.git "$REPO"
PH=$(dirname "$($HERMES config path)")        # the profile's HERMES_HOME, e.g. ~/.hermes
ls -la "$PH/plugins/"                          # there must be no simple-pay entry yet
ln -s "$REPO" "$PH/plugins/simple-pay"
ls -la "$PH/plugins/simple-pay"                # must show: simple-pay -> …/hermes-simple-pay
$HERMES plugins enable simple-pay
```

If `plugins/simple-pay` already exists as a real folder (an earlier copy or `plugins install`), `ln -s` puts the
link *inside* it and Hermes keeps loading the old copy. Remove that folder first. The card store lives in
`$PH/vault/simple-pay/` and isn't affected.

Dependencies (`cryptography`, `websockets`) already ship with Hermes.

## 2. Check the setup

```sh
$HERMES simple-pay doctor
```

- **"Terminal backend is local"**: payments are refused, because the agent's shell could read the card store.
  Either switch to `terminal.backend: docker` with an empty `docker_forward_env` (safer), or accept the risk:
  ```sh
  $HERMES config set plugins.entries.simple-pay.settings.allow_insecure true
  ```
- `approvals.mode` must not be `off` and YOLO must be off: payments need a human Yes.
- The other lines are warnings and don't block.

## 3. Add a card

In a terminal on the server (interactive only, digits echo as `*`, a wrong format is asked again):

```sh
$HERMES simple-pay card add          # alias, holder, number, expiry MM/YY, CVC, limits e.g. EUR=20
$HERMES simple-pay card list
```

Limits are per payment and per currency. They don't block: going over shows 🔴 in the prompt.

## 4. Restart and start a fresh session

```sh
$HERMES gateway restart -y --all     # if you use the messaging gateway
```

Start a new chat (`/new` in Telegram, or a new `hermes` session): the plugin's agent instructions are fixed when
a session starts.

## 5. Pay

In a direct chat with your bot (payments are refused in group chats), ask for something specific, e.g. "donate
2.50 EUR to Wikimedia with my card". You get a Yes/No message:

```
Pay **https://payments.wikimedia.org** 2.50 EUR with MASTERCARD •••• 1234?
Checks:
🟢 Site payments.wikimedia.org matches wikimedia.org
🟢 Secure connection (HTTPS)
🟢 The page shows the same amount: 2.50 EUR
…
Agent's description: Wikimedia Foundation — one-time donation
```

Check the site in bold, press Yes, and confirm 3-D Secure in your banking app if asked. `$HERMES simple-pay history`
lists what was paid.

## Updating

```sh
cd "$REPO" && git pull && find . -name __pycache__ -prune -exec rm -rf {} + && $HERMES gateway restart -y --all
```

Then start a new chat.

## Troubleshooting

- **Behaviour looks like an old version.** Run `ls -la "$PH/plugins/"`: `simple-pay` must be a link to your
  clone (see step 1).
- **The agent refuses or asks extra questions before paying.** Start a new chat. If Hermes' self-improvement added
  payment rules to its own skills, remove them (`grep -rn -i simplepay "$PH/skills/"`).
- **"No browser tab for this task"**: the agent must open the checkout page with `browser_exec` first.
- **CAPTCHA before the card form**: not handled; solve it yourself or pay manually.

## Dry run without money

`tests/cdp/fixtures` holds fake checkout pages. Serve them where Hermes' browser runs:

```sh
cd "$REPO/tests/cdp/fixtures"
python3 -m http.server 8801 --bind 127.0.0.1 &
python3 -m http.server 8802 --bind 127.0.0.1 &
```

| Page | URL | Expected |
|---|---|---|
| Plain form, 12.50 EUR | `http://127.0.0.1:8801/plain.html` | succeeded |
| Cross-site card iframe, 1234.56 USD | `http://127.0.0.1:8801/iframe.html?o=http://localhost:8802` | succeeded (🔴 over limit, 🔴 no HTTPS) |
| Stripe-like iframes + 3DS | `http://127.0.0.1:8801/stripe.html?o=http://localhost:8802` | awaiting_3ds → click "Complete" → succeeded |

Fake pages send nothing anywhere and accept any card.

## Reporting problems

Open an issue with the [payment report](https://github.com/coramba/hermes-simple-pay/issues/new?template=payment-report.yml)
form. Never include card data. Security problems go through the private form, see [SECURITY.md](../SECURITY.md).

## Removing

```sh
$HERMES plugins disable simple-pay
rm "$PH/plugins/simple-pay"          # the link only
rm -r "$PH/vault/simple-pay"         # card store, key and payment history
```
