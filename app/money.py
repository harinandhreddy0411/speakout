"""Money handling for SpeakOut.

All amounts are stored and calculated as integer paise (1 rupee = 100 paise) so that a
statement total such as Rs 14,820.60 is never silently rounded. Floats are used only when an
amount is shown on screen (see `paise_to_display`).
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

MAX_RUPEES = 100_000_000  # Rs 10 crore: anything above this is not a household bill
MAX_PAISE = MAX_RUPEES * 100

_RUPEE_WORD = {"en": "rupees", "hi": "रुपये", "te": "రూపాయలు"}
_PAISE_WORD = {"en": "paise", "hi": "पैसे", "te": "పైసలు"}
_AND_WORD = {"en": "and", "hi": "और", "te": "మరియు"}


class MoneyError(ValueError):
    """Raised when an amount cannot be read safely."""


def parse_money_to_paise(raw: str | int | float | Decimal) -> int:
    """Parse text like '14,820.60' or 'Rs. 1,480' into integer paise (half-up rounding)."""
    if isinstance(raw, bool):
        raise MoneyError("Amount is not a number.")
    text = str(raw).strip().replace(",", "").replace("₹", "").replace(" ", "")
    text = re.sub(r"^(?:rs\.?|inr)", "", text, flags=re.IGNORECASE)
    if not re.fullmatch(r"\d+(?:\.\d+)?", text):
        raise MoneyError(f"'{raw}' is not a valid amount.")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:  # pragma: no cover - guarded by the regex above
        raise MoneyError(f"'{raw}' is not a valid amount.") from exc
    paise = int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if paise > MAX_PAISE:
        raise MoneyError("Amount is larger than SpeakOut accepts.")
    return paise


def rupees_to_paise(rupees: int | float | Decimal | str) -> int:
    return parse_money_to_paise(rupees)


def paise_to_display(paise: int) -> int | float:
    """Rupee value for the screen: a whole number when there are no paise, else 2 decimals."""
    if paise % 100 == 0:
        return paise // 100
    return round(paise / 100, 2)


def _indian_group(digits: str) -> str:
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


def format_inr(paise: int) -> str:
    """'₹14,820' or '₹14,820.60' using Indian digit grouping."""
    rupees, rem = divmod(int(paise), 100)
    text = f"₹{_indian_group(str(rupees))}"
    return f"{text}.{rem:02d}" if rem else text


def upi_amount(paise: int) -> str:
    """Amount string for a UPI link: always two decimals, e.g. '14820.60'."""
    rupees, rem = divmod(int(paise), 100)
    return f"{rupees}.{rem:02d}"


def spoken_amount(paise: int, lang: str = "en") -> str:
    """Amount as read aloud, e.g. '14,820 rupees and 60 paise'."""
    lang = lang if lang in _RUPEE_WORD else "en"
    rupees, rem = divmod(int(paise), 100)
    text = f"{_indian_group(str(rupees))} {_RUPEE_WORD[lang]}"
    if rem:
        text += f" {_AND_WORD[lang]} {rem} {_PAISE_WORD[lang]}"
    return text
