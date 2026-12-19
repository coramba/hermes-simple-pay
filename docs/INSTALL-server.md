# Installing simple-pay on your Hermes server

This installs the plugin into your **existing** Hermes profile straight from your git clone, for a real test
payment (a mobile top-up) triggered from Telegram. Hermes then reports back into the repo.

Placeholders used below:

```sh
REPO=~/hermes-simple-pay     # your clone
HERMES="hermes"              # or: HERMES="hermes -p <your-profile>" if you don't use the default profile
```

## Read first: the risk with a real card

The plugin refuses to pay when the agent's own shell could read the card store, which is the case with
`terminal.backend: local`. Run `$HERMES simple-pay doctor` to see where you stand (step 3). Then pick one:

- **A. Docker backend (recommended for keeping a card long-term).** Set `terminal.backend: docker` with an
  empty `docker_forward_env`. The shell then can't see the store. Note: Hermes' shell then can't see your repo
  either, so for the feedback step (7) you'd mount the clone into the container or write the report yourself.
- **B. `allow_insecure: true` for the test period.** The plugin then pays despite the local backend. A
  prompt-injected agent (for example, from a malicious web page) could read the card number and CVC through
  its shell. Limit the damage:
  - use a card with a small balance, or a virtual or disposable card from your bank;
  - set a tight per-payment limit;
  - remove the card, or switch `allow_insecure` back off, when the test is done (step 8).

Even with A, `browser_exec` runs Python on the host and could reach the store. That residual risk is
documented in the README. Your bank's 3-D Secure confirmation in the banking app is the last line of defence
whatever you pick.

## 1. Update the clone

```sh
cd "$REPO"
git remote set-url origin https://github.com/coramba/hermes-simple-pay.git
git pull
```

## 2. Install the plugin from the clone

Link the clone into your profile's plugin dir, so a `git pull` is all an update needs:

```sh
PH=$($HERMES config path | xargs dirname)      # your profile's HERMES_HOME, e.g. ~/.hermes
ln -s "$REPO" "$PH/plugins/simple-pay"
$HERMES plugins enable simple-pay
$HERMES simple-pay --help                       # CLI is there → plugin loaded
```

Dependencies (`cryptography`, `websockets`) already ship with Hermes. The plugin needs
`plugins.isolation: in_process`, which is the default.

## 3. Check the setup

```sh
$HERMES simple-pay doctor
```

- **"Terminal backend is local"** → choose A or B above. For B:
  `$HERMES config set plugins.entries.simple-pay.settings.allow_insecure true`
- **`approvals.mode`** must stay `manual` or `smart`. With `off` or YOLO, every payment is refused by design.
- **"approvals.approvers is [\"*\"]"** is only a warning. In a Telegram DM only you can answer anyway.
  Narrow it to your Telegram user id if your bot is in group chats.

Run `doctor` again until it says payments are allowed.

## 4. Add your card

Run this in an SSH terminal on the server. It is interactive only: number, expiry and CVC are read hidden and
never appear in shell history.

```sh
$HERMES simple-pay card add
#   alias:  main
#   limits: e.g. EUR=20     ← the per-payment cap; use the currency the top-up site charges in
$HERMES simple-pay card list                    # shows only e.g. "VISA •••• 1234"
```

A payment in a currency with no limit set is refused. Add more with `$HERMES simple-pay card limits main EUR=20 USD=20`.

## 5. Restart the gateway

The Telegram gateway loads plugins at start. Restart it the way you run it (systemd unit, `hermes gateway`…),
now and after every `git pull`.

## 6. Run the test from Telegram

Use your **direct chat with the bot**: payments are refused in group chats. Then:

1. Send your mobile top-up prompt. Add one line so the agent knows how to pay, e.g.:
   > Pay with simple-pay (card "main"); fill everything except the card fields yourself.
2. The agent fills the phone number and amount with `browser_exec`, then calls `simplepay_prepare`.
   - **"amount mismatch"**: the page total differs from what the agent expected. It asks you; answer only if
     the page amount is right.
   - **"no card fields found"**: the agent can retry with `field_hints`, or the site needs a fix in the
     plugin (report it, step 7).
3. A **Yes/No message with buttons** arrives. It shows the site origin in bold, the amount, the card and the
   agent's description. Check that the origin is the real top-up site, then press **Yes**. You have 5 minutes.
4. The plugin types the card into the page and submits. If your bank asks, **confirm the payment in your
   banking app**. The agent keeps waiting via `simplepay_wait` and reports succeeded or failed.

Afterwards, see what was recorded:

```sh
$HERMES simple-pay history
```

Things worth checking on the way:
- the approval text and its language;
- that no card digits appear anywhere in the Telegram chat;
- that pressing **No** on a second attempt leaves the page untouched;
- that repeating the same top-up within 10 minutes is caught as a possible duplicate.

## 7. Report back through the repo

After the test, send the bot something like:

```text
Write a test report for the simple-pay plugin to <REPO>/feedback/<YYYY-MM-DD>-mobile-topup.md
following <REPO>/feedback/TEMPLATE.md: every simplepay_* tool call and its result, the approval text,
the site URL, the final status, and anything that went wrong or was confusing.
Never include card data. Then: git -C <REPO> add feedback && git -C <REPO> commit -m "feedback: mobile top-up" && git -C <REPO> push
```

Pushing needs git credentials for the server user (a deploy key with write access, or `gh auth login`). The
plugin's tripwire doesn't block the repo, only the card store. I then pull the report, fix what it found and
push; you `git pull` and restart the gateway (step 5).

## 8. After testing

Use option B only for the test period, then do one of these:

```sh
$HERMES simple-pay card remove main                                        # drop the card
$HERMES config set plugins.entries.simple-pay.settings.allow_insecure false   # refuse payments again
```

## Optional: dry run without money

`tests/cdp/fixtures` holds fake checkout pages with no real payment provider. Serve them on the server, where
Hermes' browser runs:

```sh
cd "$REPO/tests/cdp/fixtures"
python3 -m http.server 8801 --bind 127.0.0.1 &
python3 -m http.server 8802 --bind 127.0.0.1 &
```

Then ask the agent from Telegram to pay on one of these pages. Nothing is charged, and the pages never send
card data anywhere.

| Page | URL | Page total | Expected |
|---|---|---|---|
| Plain form | `http://127.0.0.1:8801/plain.html` | 12.50 EUR | succeeded |
| Card fields in a cross-site iframe | `http://127.0.0.1:8801/iframe.html?o=http://localhost:8802` | 1234.56 USD | refused as over limit, which is also a useful check |
| Stripe-like 3 iframes + 3DS | `http://127.0.0.1:8801/stripe.html?o=http://localhost:8802` | none (not verified) | awaiting_3ds → click "Complete" → succeeded |

The dry run checks that fields are found, approval works, typing works and limits apply. Fake pages accept
any typed card, real or not.

## Removing

```sh
$HERMES plugins disable simple-pay
rm "$PH/plugins/simple-pay"          # the symlink only
rm -r "$PH/vault/simple-pay"         # card store, key and payment history
```
