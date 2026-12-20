"""`hermes simple-pay ...`: card management, history and doctor. Prints masked data only."""

import os
import sys
from datetime import datetime

from . import cards, ledger, security, store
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
    sub.add_parser("history", help="recent payments").add_argument("-n", type=int, default=20)
    sub.add_parser("doctor", help="check the security setup")


def handle(args) -> int:
    try:
        if args.sp_cmd == "card":
            {"add": card_add, "list": card_list, "remove": card_remove,
             "default": card_default, "limits": card_limits}[args.sp_card](args)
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


def _fmt_limits(limits: dict, lang=None) -> str:
    return ", ".join(f"{c} {v}" for c, v in sorted(limits.items())) or t("cli.no_limits", lang)


def _masked(prompt: str) -> str:
    """Read a line echoing digits as '*' and anything else (e.g. '/', spaces) as typed."""
    import termios
    import tty
    fd, chars = sys.stdin.fileno(), []
    old = termios.tcgetattr(fd)
    print(prompt, end="", flush=True)
    try:
        tty.setraw(fd)
        while (ch := os.read(fd, 1).decode(errors="ignore")) not in ("\r", "\n"):
            if ch in ("\x03", "\x04"):
                raise KeyboardInterrupt
            if ch in ("\x7f", "\b"):
                if chars:
                    chars.pop()
                    print("\b \b", end="", flush=True)
            elif ch.isprintable():
                chars.append(ch)
                print("*" if ch.isdigit() else ch, end="", flush=True)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        print()
    return "".join(chars)


def _ask(read, prompt_key: str, parse):
    """Re-ask until `parse` accepts the answer (it raises Refuse otherwise)."""
    while True:
        try:
            return parse(read(t(prompt_key)))
        except Refuse as e:
            print(t(e.key, **e.vars), file=sys.stderr)


def check_alias(s: str, all_cards: list) -> str:
    if not (s := s.strip()):
        raise Refuse("error.alias_empty")
    if any(c.alias == s for c in all_cards):
        raise Refuse("error.alias_exists", alias=s)
    return s


def check_pan(s: str) -> str:
    if not cards.luhn(s := cards.digits(s)):
        raise Refuse("error.invalid_pan")
    return s


def check_expiry(s: str, card: cards.Card) -> None:
    """Set the card's expiry; refuse a malformed or past one."""
    if (e := cards.parse_expiry(s)) is None:
        raise Refuse("error.invalid_expiry")
    card.exp_month, card.exp_year = e
    if cards.is_expired(card):
        raise Refuse("error.card_expired", card=card.label)


def check_cvc(s: str, brand: str) -> str:
    if not cards.cvc_ok(s := s.strip(), brand):
        raise Refuse("error.invalid_cvc", n=4 if brand == "amex" else 3)
    return s


def card_add(args) -> None:
    if not sys.stdin.isatty():
        raise Refuse("cli.interactive_only")
    all_cards = store.load()
    card = cards.Card(alias=_ask(input, "cli.prompt.alias", lambda s: check_alias(s, all_cards)),
                      holder=input(t("cli.prompt.holder")).strip(),
                      pan=_ask(_masked, "cli.prompt.pan", check_pan), exp_month=0, exp_year=0, cvc="",
                      default=not all_cards)
    _ask(_masked, "cli.prompt.expiry", lambda s: check_expiry(s, card))
    card.cvc = _ask(_masked, "cli.prompt.cvc", lambda s: check_cvc(s, card.brand))
    card.limits = _ask(input, "cli.prompt.limits", lambda s: parse_limits(s.split()))
    store.save(all_cards + [card])
    print(t("cli.card_added", card=card.label, alias=card.alias))


def card_lines(lang=None) -> list[str]:
    all_cards = store.load()
    if not all_cards:
        return [t("cli.no_cards", lang)]
    out = []
    for c in all_cards:
        s = c.summary()
        marks = [t("cli.mark_default", lang)] * c.default + [t("cli.mark_expired", lang)] * s["expired"]
        out.append(f"{c.alias:<12} {s['card']}  {s['expiry']}  {_fmt_limits(c.limits, lang)}"
                   + (f"  [{', '.join(marks)}]" if marks else ""))
    return out


def card_list(args) -> None:
    print("\n".join(card_lines()))


def remove_card(alias: str) -> cards.Card:
    all_cards = store.load()
    card = _find(all_cards, alias)
    rest = [c for c in all_cards if c is not card]
    if card.default and rest:
        rest[0].default = True
    store.save(rest)
    return card


def make_default(alias: str) -> cards.Card:
    all_cards = store.load()
    card = _find(all_cards, alias)
    for c in all_cards:
        c.default = c is card
    store.save(all_cards)
    return card


def set_limits(alias: str, pairs, replace: bool = False) -> cards.Card:
    """Merge CUR=MAX pairs into the card's limits (`replace`: start from none)."""
    all_cards = store.load()
    card = _find(all_cards, alias)
    card.limits = parse_limits(pairs, None if replace else card.limits)
    store.save(all_cards)
    return card


def card_remove(args) -> None:
    print(t("cli.card_removed", alias=remove_card(args.alias).alias))


def card_default(args) -> None:
    print(t("cli.default_set", alias=make_default(args.alias).alias))


def card_limits(args) -> None:
    card = set_limits(args.alias, args.pairs)
    print(t("cli.limits_set", alias=card.alias, limits=_fmt_limits(card.limits)))


def history_line(e: dict) -> str:
    when = datetime.fromtimestamp(e["ts"]).strftime("%Y-%m-%d %H:%M")
    return f"{when}  {e['id']}  {e['origin']}  {e['amount']} {e['currency']}  {e['card']}  {e['status']}"


def history_lines(n: int, lang=None) -> list[str]:
    return [history_line(e) for e in ledger.history(n)] or [t("cli.history_empty", lang)]


def history(n: int) -> None:
    print("\n".join(history_lines(n)))


def doctor_lines(lang=None) -> tuple[list[str], int]:
    """The doctor report and its exit code (1 while payments are refused)."""
    problems, allowed = security.problems(), security.insecure_allowed(security.plugin_settings())
    head = "cli.doctor_ok" if not problems else "cli.doctor_insecure_allowed" if allowed else "cli.doctor_problems"
    lines = [t(head, lang), *(f"  ✗ {t(k, lang)}" for k in problems), t("cli.doctor_warnings", lang),
             *(f"  ! {t(k, lang)}" for k in security.warnings())]
    return lines, 1 if problems and not allowed else 0


def doctor() -> int:
    lines, code = doctor_lines()
    print("\n".join(lines))
    return code
