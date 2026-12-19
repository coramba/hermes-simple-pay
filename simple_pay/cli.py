"""`hermes simple-pay ...`: card management, key backend, history and doctor. Prints masked data only."""

import getpass
import sys
from datetime import datetime

from . import cards, keys, ledger, security, store
from .i18n import Refuse, t


def setup(parser) -> None:
    sub = parser.add_subparsers(dest="sp_cmd", required=True)
    card = sub.add_parser("card", help="manage cards").add_subparsers(dest="sp_card", required=True)
    card.add_parser("add", help="add a card (interactive)")
    card.add_parser("list", help="list cards")
    for name, help in (("remove", "remove a card"), ("default", "make a card the default")):
        card.add_parser(name, help=help).add_argument("alias")
    lim = card.add_parser("limits", help="set per-payment limits, e.g. EUR=100 USD=50 (EUR= removes)")
    lim.add_argument("alias")
    lim.add_argument("pairs", nargs="+", metavar="CUR=MAX")
    key = sub.add_parser("key", help="store key backend").add_subparsers(dest="sp_key", required=True)
    key.add_parser("status", help="show the key backend")
    key.add_parser("migrate", help="move the key").add_argument("--to", required=True, choices=["keychain", "file"])
    sub.add_parser("history", help="recent payments").add_argument("-n", type=int, default=20)
    sub.add_parser("doctor", help="check the security setup")


def handle(args) -> int:
    try:
        if args.sp_cmd == "card":
            {"add": card_add, "list": card_list, "remove": card_remove,
             "default": card_default, "limits": card_limits}[args.sp_card](args)
        elif args.sp_cmd == "key":
            key_cmd(args)
        elif args.sp_cmd == "history":
            history(args.n)
        else:
            return doctor()
    except Refuse as e:
        print(t(e.key, **e.vars), file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\n" + t("cli.cancelled"), file=sys.stderr)
        return 1
    except RuntimeError as e:  # store/key errors: messages never carry card data
        print(t("cli.error", message=e), file=sys.stderr)
        return 1
    return 0


def _find(all_cards: list, alias: str) -> cards.Card:
    for c in all_cards:
        if c.alias == alias:
            return c
    raise Refuse("error.unknown_card", alias=alias)


def parse_limits(pairs, current: dict | None = None) -> dict:
    limits = dict(current or {})
    for pair in pairs:
        cur, sep, amount = pair.partition("=")
        cur = cur.strip().upper()
        if not sep or len(cur) != 3 or not cur.isalpha():
            raise Refuse("error.invalid_limits")
        if not amount.strip():
            limits.pop(cur, None)
            continue
        value = cards.parse_amount(amount)
        if value is None or value <= 0:
            raise Refuse("error.invalid_limits")
        limits[cur] = str(value)
    return limits


def _fmt_limits(limits: dict) -> str:
    return ", ".join(f"{c} {v}" for c, v in sorted(limits.items())) or t("cli.no_limits")


def card_add(args) -> None:
    if not sys.stdin.isatty():
        raise Refuse("cli.interactive_only")
    all_cards = store.load()
    alias = input(t("cli.prompt.alias")).strip()
    if not alias:
        raise Refuse("error.alias_empty")
    if any(c.alias == alias for c in all_cards):
        raise Refuse("error.alias_exists", alias=alias)
    holder = input(t("cli.prompt.holder")).strip()
    pan = cards.digits(getpass.getpass(t("cli.prompt.pan")))
    if not cards.luhn(pan):
        raise Refuse("error.invalid_pan")
    expiry = cards.parse_expiry(getpass.getpass(t("cli.prompt.expiry")))
    if expiry is None:
        raise Refuse("error.invalid_expiry")
    card = cards.Card(alias=alias, holder=holder, pan=pan, exp_month=expiry[0], exp_year=expiry[1], cvc="",
                      default=not all_cards)
    if cards.is_expired(card):
        raise Refuse("error.card_expired", card=card.label)
    card.cvc = getpass.getpass(t("cli.prompt.cvc")).strip()
    if not cards.cvc_ok(card.cvc, card.brand):
        raise Refuse("error.invalid_cvc", n=4 if card.brand == "amex" else 3)
    card.limits = parse_limits(input(t("cli.prompt.limits")).split())
    store.save(all_cards + [card])
    print(t("cli.card_added", card=card.label, alias=alias))


def card_list(args) -> None:
    all_cards = store.load()
    if not all_cards:
        print(t("cli.no_cards"))
    for c in all_cards:
        s = c.summary()
        marks = [t("cli.mark_default")] * c.default + [t("cli.mark_expired")] * s["expired"]
        print(f"{c.alias:<12} {s['card']}  {s['expiry']}  {_fmt_limits(c.limits)}"
              + (f"  [{', '.join(marks)}]" if marks else ""))


def card_remove(args) -> None:
    all_cards = store.load()
    card = _find(all_cards, args.alias)
    rest = [c for c in all_cards if c is not card]
    if card.default and rest:
        rest[0].default = True
    store.save(rest)
    print(t("cli.card_removed", alias=card.alias))


def card_default(args) -> None:
    all_cards = store.load()
    card = _find(all_cards, args.alias)
    for c in all_cards:
        c.default = c is card
    store.save(all_cards)
    print(t("cli.default_set", alias=card.alias))


def card_limits(args) -> None:
    all_cards = store.load()
    card = _find(all_cards, args.alias)
    card.limits = parse_limits(args.pairs, card.limits)
    store.save(all_cards)
    print(t("cli.limits_set", alias=card.alias, limits=_fmt_limits(card.limits)))


def key_cmd(args) -> None:
    if args.sp_key == "migrate":
        keys.migrate(args.to)
        print(t("cli.key_migrated", backend=args.to))
    else:
        s = keys.status()
        print(t("cli.key_status", backend=s["backend"], state=t("cli.key_present" if s["present"] else "cli.key_missing")))


def history(n: int) -> None:
    entries = ledger.history(n)
    if not entries:
        print(t("cli.history_empty"))
    for e in entries:
        when = datetime.fromtimestamp(e["ts"]).strftime("%Y-%m-%d %H:%M")
        print(f"{when}  {e['id']}  {e['origin']}  {e['amount']} {e['currency']}  {e['card']}  {e['status']}")


def doctor() -> int:
    problems, allowed = security.problems(), security.plugin_settings().get("allow_insecure")
    print(t("cli.doctor_ok") if not problems else t("cli.doctor_insecure_allowed" if allowed else "cli.doctor_problems"))
    for key in problems:
        print(f"  ✗ {t(key)}")
    print(t("cli.doctor_warnings"))
    for key in security.warnings():
        print(f"  ! {t(key)}")
    return 1 if problems and not allowed else 0
