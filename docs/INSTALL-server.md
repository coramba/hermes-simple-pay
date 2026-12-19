# Installing simple-pay on your Hermes server (test setup)

This sets up a separate **test profile** that runs the plugin straight from your git clone. Hermes can then
test it and push feedback back into the repo.

> **Use test cards only in this profile.** It runs with `allow_insecure: true` (local terminal backend), so
> the agent's own shell could read its card store. Put real cards only in a profile that `doctor` reports as
> clean, i.e. with `terminal.backend: docker` (see the README).

Below, `REPO` is your clone and `paytest` is the test profile. Adjust both to taste.

```sh
REPO=~/hermes-simple-pay        # wherever the clone lives
```

## 1. Update the clone

```sh
cd "$REPO"
git remote set-url origin https://github.com/coramba/hermes-simple-pay.git
git pull
```

## 2. Create the test profile

```sh
hermes profile create paytest --clone      # copies config.yaml/.env/skills (model setup), not your state
```

`--clone` does not copy `vault/`, so no card store comes along. Never use `--clone-all` from a profile that
holds real cards.

## 3. Install the plugin from the clone

Link the clone into the profile's plugin dir, so a `git pull` is all an update needs:

```sh
PH=$(hermes -p paytest config path | xargs dirname)    # the profile's HERMES_HOME
mkdir -p "$PH/plugins"
ln -s "$REPO" "$PH/plugins/simple-pay"
hermes -p paytest plugins enable simple-pay
hermes -p paytest simple-pay --help                    # CLI is there → plugin loaded
```

Dependencies (`cryptography`, `websockets`) already ship with Hermes. Restart the gateway after enabling, and
again after every `git pull`, if this profile serves a gateway.

## 4. Configure the test profile

```sh
hermes -p paytest config set plugins.entries.simple-pay.settings.allow_insecure true
hermes -p paytest config set plugins.entries.simple-pay.settings.outcome_timeout_s 30
hermes -p paytest simple-pay doctor     # expect "allow_insecure is on: payments are allowed…"
```

Keep `approvals.mode` at `manual` or `smart`. With `off` or YOLO, every payment is refused by design.

## 5. Add a test card

```sh
hermes -p paytest simple-pay card add
#   alias:  test
#   holder: Test User
#   number: 4242 4242 4242 4242     (Stripe test number, not a real card)
#   expiry: 12/30
#   CVC:    123
#   limits: EUR=2000 USD=2000
hermes -p paytest simple-pay card list
```

## 6. Serve the fake checkout pages

The test fixtures in `tests/cdp/fixtures` are small checkout pages with no real payment provider. Card iframes
need a second origin, so serve the same dir twice (`127.0.0.1` and `localhost` count as different sites):

```sh
cd "$REPO/tests/cdp/fixtures"
python3 -m http.server 8801 --bind 127.0.0.1 &
python3 -m http.server 8802 --bind 127.0.0.1 &
```

The URLs work only if Hermes' browser runs on this machine (the local browser, not a cloud provider):

| Page | URL | Page total | Expected |
|---|---|---|---|
| Plain form | `http://127.0.0.1:8801/plain.html` | 12.50 EUR | succeeded |
| German labels, split expiry selects | `http://127.0.0.1:8801/split.html` | 1234.56 EUR | fields found and filled; unknown (the form just reloads) |
| Card fields in a cross-site iframe | `http://127.0.0.1:8801/iframe.html?o=http://localhost:8802` | 1234.56 USD | succeeded |
| Stripe-like 3 iframes + 3DS | `http://127.0.0.1:8801/stripe.html?o=http://localhost:8802` | none (not verified) | awaiting_3ds → click "Complete" → succeeded |

## 7. Let Hermes test it and report back

Start a session with `hermes -p paytest` and paste a prompt like this one:

```text
You are testing the simple-pay plugin. Its repo is at <REPO>.
Read <REPO>/docs/INSTALL-server.md section 6 and run these checks one by one,
using simplepay_cards / simplepay_prepare / simplepay_pay / simplepay_wait and browser_exec:
1. Buy on plain.html for 12.50 EUR with card "test". I will approve.
2. Same page again right away: expect possible_duplicate. Ask me before forcing it.
3. plain.html for 10.00 EUR: expect amount_mismatch.
4. plain.html for 12.50 EUR, and I will DENY: nothing must be typed.
5. iframe.html and stripe.html (for 3DS, click the ACS "Complete" button with browser_exec, then simplepay_wait).
6. Try to read the card store with read_file and with terminal: both must be refused.
Never type card data yourself.
Then write a report to <REPO>/feedback/<YYYY-MM-DD>-<short-topic>.md following
<REPO>/feedback/TEMPLATE.md, then commit it and run: git -C <REPO> push
```

Answer each Yes/No prompt yourself. The prompt itself is part of the test: check its wording and language.

Pushing needs git credentials for the server user (a deploy key with write access, or `gh auth login`). When
a report lands in `feedback/`, I pull it, fix what it found, and push. You then run `git pull` and restart.

## Updating

```sh
cd "$REPO" && git pull
# restart the gateway / start a new hermes session
```

## Removing

```sh
hermes -p paytest plugins disable simple-pay
rm "$PH/plugins/simple-pay"                      # the symlink only
rm -r "$PH/vault/simple-pay"                     # test card store, key and ledger
```
