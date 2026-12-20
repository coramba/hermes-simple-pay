# Security

simple-pay stores payment cards and types them into checkout pages. If you find a security problem, please report it privately.

## How to report

**Please don't open a public issue.** A public report shows attackers the problem before
it is fixed, and people's real cards could be at risk. Use GitHub's private report form instead:
https://github.com/coramba/hermes-simple-pay/security/advisories/new

Please include:
- what an attacker can do
- steps to reproduce
- the plugin commit, Hermes version, terminal backend and OS

**Never send real card data** (number, expiry, CVC), screenshots that show it, or files from
`<HERMES_HOME>/vault/simple-pay/`. Use a test card such as `4242 4242 4242 4242`.

I'll reply within 7 days. I work on this alone, so fixes may take time. I'll credit you
in the release notes unless you ask me not to.

## What to report

- someone reads the card store or key without the user's action
- a payment goes through with no human answer to the Yes/No prompt
- card data shows up in tool results, logs, the ledger, chat or screenshots
- the prompt shows wrong checks (site, amount, HTTPS…)
- the card gets typed into a site or frame the user did not approve

## Known limits

The README covers these under "Security model". They are not bugs:
- `browser_exec` can read the store if the agent is compromised
- with `allow_insecure: true` and the `local` terminal backend, the agent's shell can read the store
- `hermes profile create --clone-all` copies the card store
- the tripwire only catches simple attempts

If you find a real attack that goes beyond what the README says, please report it.

If the problem is in Hermes itself and not in simple-pay, report it to the Hermes team:
[NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent).
