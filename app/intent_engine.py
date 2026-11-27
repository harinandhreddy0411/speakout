import re
from dataclasses import dataclass, field
from typing import Any

from app.normalizer import normalize_text

UNKNOWN_BILLER_MARKERS = [
    "hdfc life",
    "icici",
    "axis",
    "kotak",
    "amex",
    "citibank",
    "indusind",
    "lic",
    "idfc",
    "yes bank",
]

MONTH_NAMES = [
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
]

EXACT_CONFIRM_PATTERNS = [
    r"\bconfirm\s+pay\b",
    r"\bconfirm\s+payment\b",
    r"\byes\s+confirm\b",
    r"\bconfirm\s+now\b",
]


@dataclass
class ParsedIntent:
    intent: str
    normalized_text: str
    biller_query: str | None = None
    unknown_biller: str | None = None
    item_query: str | None = None
    time_window: str | None = None
    month_query: str | None = None
    choice_index: int | None = None
    pay_amount_type: str | None = None
    slots: dict[str, Any] = field(default_factory=dict)


class IntentEngine:
    def parse(
        self,
        raw_text: str,
        current_state: str,
        bills: list[dict[str, Any]],
        card_emis: list[dict[str, Any]],
        loan_emis: list[dict[str, Any]],
    ) -> ParsedIntent:
        norm = normalize_text(raw_text)
        if not norm:
            return ParsedIntent(intent="NO_INTENT", normalized_text=norm)

        if any(w in norm.split() for w in ("cancel", "stop", "abort", "nevermind")):
            return ParsedIntent(intent="CANCEL", normalized_text=norm)

        if any(w in norm.split() for w in ("repeat", "again")):
            return ParsedIntent(intent="REPEAT", normalized_text=norm)

        if "son" in norm.split() or "family" in norm.split() or "whatsapp" in norm.split():
            return ParsedIntent(intent="ASK_FAMILY", normalized_text=norm)

        if any(re.search(pat, norm) for pat in EXACT_CONFIRM_PATTERNS):
            return ParsedIntent(intent="CONFIRM_PAY", normalized_text=norm)

        if current_state == "CONFIRMING_PAYMENT" and "confirm" in norm.split():
            return ParsedIntent(intent="INVALID_CONFIRM", normalized_text=norm)

        if current_state == "SELECTING_PAY_AMOUNT":
            if "minimum" in norm or "min" in norm.split():
                return ParsedIntent(intent="SELECT_PAY_AMOUNT", normalized_text=norm, pay_amount_type="MINIMUM")
            if "total" in norm or "full" in norm.split():
                return ParsedIntent(intent="SELECT_PAY_AMOUNT", normalized_text=norm, pay_amount_type="TOTAL")

        if current_state == "DISAMBIGUATING":
            choice = self._extract_disambiguation_choice(norm)
            if choice is not None:
                return ParsedIntent(intent="DISAMBIGUATE_CHOICE", normalized_text=norm, choice_index=choice)

        unknown_biller = self._detect_unknown_biller(norm)
        biller_query = self._extract_known_biller(norm, bills, loan_emis)
        item_query = self._extract_item(norm, card_emis, loan_emis)
        time_window = self._extract_time_window(norm)
        month_query = self._extract_month(norm)

        if current_state == "DISAMBIGUATING" and (item_query or biller_query):
            return ParsedIntent(
                intent="DISAMBIGUATE_CHOICE",
                normalized_text=norm,
                biller_query=biller_query,
                item_query=item_query,
            )

        if "scam" in norm or "fake" in norm or "fraud" in norm or "message real" in norm:
            return ParsedIntent(intent="CHECK_SCAM", normalized_text=norm)

        if "print" in norm or "statement" in norm or "pdf" in norm:
            return ParsedIntent(
                intent="PRINT_STATEMENT",
                normalized_text=norm,
                biller_query=biller_query,
                unknown_biller=unknown_biller,
                month_query=month_query,
            )

        if "pay" in norm.split() or "payment" in norm.split():
            return ParsedIntent(
                intent="INITIATE_PAY",
                normalized_text=norm,
                biller_query=biller_query,
                unknown_biller=unknown_biller,
                item_query=item_query,
            )

        if "emi" in norm.split() or "months" in norm or "remaining" in norm or item_query:
            return ParsedIntent(
                intent="QUERY_EMI",
                normalized_text=norm,
                biller_query=biller_query,
                unknown_biller=unknown_biller,
                item_query=item_query,
            )

        if "bill" in norm or "bills" in norm or "due" in norm or time_window:
            if "bill" in norm or "bills" in norm or "due" in norm or biller_query or unknown_biller:
                return ParsedIntent(
                    intent="QUERY_BILLS_DUE",
                    normalized_text=norm,
                    biller_query=biller_query,
                    unknown_biller=unknown_biller,
                    time_window=time_window,
                )

        return ParsedIntent(intent="NO_INTENT", normalized_text=norm)

    def _detect_unknown_biller(self, norm: str) -> str | None:
        for marker in UNKNOWN_BILLER_MARKERS:
            if marker in norm:
                return marker.upper()
        return None

    def _extract_known_biller(
        self,
        norm: str,
        bills: list[dict[str, Any]],
        loan_emis: list[dict[str, Any]],
    ) -> str | None:
        if "hdfc life" in norm:
            return None
        for b in bills:
            key = b["biller_key"].lower()
            if key in norm or (key == "bescom" and "electricity" in norm):
                return key
        for loan in loan_emis:
            lender_first = loan["lender_name"].lower().split()[0]
            if lender_first in norm:
                return lender_first
        return None

    def _extract_item(
        self,
        norm: str,
        card_emis: list[dict[str, Any]],
        loan_emis: list[dict[str, Any]],
    ) -> str | None:
        keywords = ["samsung", "tv", "lg", "fridge", "voltas", "ac"]
        for kw in keywords:
            if kw in norm.split():
                return kw
        for emi in card_emis:
            for tok in emi["merchant_name"].lower().split():
                if len(tok) > 2 and tok in norm.split():
                    return tok
        for loan in loan_emis:
            for tok in loan["item_name"].lower().split():
                if len(tok) > 2 and tok in norm.split():
                    return tok
        return None

    def _extract_time_window(self, norm: str) -> str | None:
        if "today" in norm.split():
            return "today"
        if "tomorrow" in norm.split():
            return "tomorrow"
        if "this week" in norm or "week" in norm.split():
            return "this_week"
        if "next month" in norm:
            return "next_month"
        return None

    def _extract_month(self, norm: str) -> str | None:
        for m in MONTH_NAMES:
            if m in norm:
                return m.capitalize()
        return None

    def _extract_disambiguation_choice(self, norm: str) -> int | None:
        words = norm.split()
        if "first" in words or "1" in words or "one" in words:
            return 0
        if "second" in words or "2" in words or "two" in words:
            return 1
        return None