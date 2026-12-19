"""Card model, Luhn/brand/expiry checks, masking and per-currency max_per_tx limits."""

import datetime as dt
import re
import secrets
from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation

# Checked in order; first prefix match wins.
_BRANDS = [
    ("amex", r"3[47]"),
    ("visa", r"4"),
    ("mastercard", r"5[1-5]|222[1-9]|22[3-9]\d|2[3-6]\d\d|27[01]\d|2720"),
    ("discover", r"6011|65|64[4-9]"),
    ("jcb", r"35(?:2[89]|[3-8]\d)"),
    ("diners", r"3(?:0[0-5]|[689])"),
    ("unionpay", r"62"),
    ("maestro", r"5[06-8]|6"),
]


@dataclass
class Card:
    alias: str
    holder: str
    pan: str = field(repr=False)
    exp_month: int
    exp_year: int
    cvc: str = field(repr=False)
    brand: str = ""
    default: bool = False
    limits: dict[str, str] = field(default_factory=dict)  # currency -> max_per_tx (decimal string)
    id: str = field(default_factory=lambda: "card_" + secrets.token_hex(4))

    def __post_init__(self):
        self.brand = self.brand or detect_brand(self.pan)

    @property
    def label(self) -> str:
        return mask(self.brand, self.pan)

    def to_dict(self) -> dict:
        return asdict(self)

    def summary(self) -> dict:
        """Agent-safe view: no PAN, no CVC."""
        return {
            "alias": self.alias, "card": self.label, "brand": self.brand, "last4": self.pan[-4:],
            "expiry": f"{self.exp_month:02d}/{self.exp_year % 100:02d}", "expired": is_expired(self),
            "default": self.default, "limits": dict(self.limits),
        }


def digits(s: str) -> str:
    return re.sub(r"[\s-]", "", s)


def luhn(pan: str) -> bool:
    if not pan.isdigit() or not 12 <= len(pan) <= 19:
        return False
    total = 0
    for i, ch in enumerate(reversed(pan)):
        d = int(ch) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def detect_brand(pan: str) -> str:
    return next((b for b, rx in _BRANDS if re.match(rx, pan)), "card")


def mask(brand: str, pan: str) -> str:
    return f"{brand.upper()} •••• {pan[-4:]}"


def cvc_ok(cvc: str, brand: str) -> bool:
    return cvc.isdigit() and len(cvc) == (4 if brand == "amex" else 3)


def parse_expiry(s: str) -> tuple[int, int] | None:
    """'MM/YY' or 'MM/YYYY' -> (month, 4-digit year)."""
    m = re.fullmatch(r"\s*(\d{1,2})\s*/\s*(\d{2}|\d{4})\s*", s)
    if not m or not 1 <= int(m[1]) <= 12:
        return None
    year = int(m[2])
    return int(m[1]), year + 2000 if year < 100 else year


def is_expired(card: Card, today: dt.date | None = None) -> bool:
    today = today or dt.date.today()
    return (card.exp_year, card.exp_month) < (today.year, today.month)


def parse_amount(value) -> Decimal | None:
    try:
        d = Decimal(str(value).strip())
    except InvalidOperation:
        return None
    return d if d.is_finite() and d >= 0 else None


def check_limit(card: Card, amount, currency: str) -> tuple[str, str, dict]:
    """An approval check: ok within the limit, fail over it, warn when the currency has no limit."""
    currency = currency.upper()
    limit = card.limits.get(currency)
    vars = {"amount": amount, "currency": currency, "limit": limit}
    if limit is None:
        return "warn", "check.no_limit", vars
    return ("fail", "check.over_limit", vars) if Decimal(str(amount)) > Decimal(limit) else ("ok", "check.limit_ok", vars)
