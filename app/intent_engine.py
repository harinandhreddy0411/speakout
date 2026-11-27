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

LANGUAGE_SWITCH_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"^\s*(?:telugu|తెలుగు)\s*$|"
            r"\b(?:switch|change|speak|talk)\s+(?:to|in)\s+telugu\b|"
            r"\bin\s+telugu\b|"
            r"\btelugu\s+(?:lo|mein|me)\b|"
            r"\btelugu\s+(?:cheppu|cheppandi|matladu|matladandi|bolo|please)\b|"
            r"తెలుగులో|తెలుగు\s*(?:చెప్పు|చెప్పండి|మాట్లాడు|మాట్లాడండి)",
            re.IGNORECASE,
        ),
        "te",
    ),
    (
        re.compile(
            r"^\s*(?:hindi|हिंदी|हिन्दी)\s*$|"
            r"\b(?:switch|change|speak|talk)\s+(?:to|in)\s+hindi\b|"
            r"\bin\s+hindi\b|"
            r"\bhindi\s+(?:mein|me)\b|"
            r"\bhindi\s+(?:bolo|baat|batao|please)\b|"
            r"हिंदी\s*में|हिन्दी\s*में|हिंदी\s*(?:बोलो|बताओ)",
            re.IGNORECASE,
        ),
        "hi",
    ),
    (
        re.compile(
            r"^\s*english\s*$|"
            r"\b(?:switch|change|speak|talk)\s+(?:to|in)\s+english\b|"
            r"\bin\s+english\b|"
            r"\benglish\s+(?:mein|me|lo)\b|"
            r"\benglish\s+(?:bolo|cheppu|matladu|please)\b",
            re.IGNORECASE,
        ),
        "en",
    ),
]

PHONETIC_STT_REPAIRS = [
    (r"\b(?:best\s+come|best\s+com|bes\s+com|base\s+come|west\s*com|bess\s+come)\b", "bescom"),
    (r"\b(?:h\s+d\s+f\s+c|hd\s+fc|hdf\s+sea|age\s+dfc|hdsc)\b", "hdfc"),
    (r"\b(?:s\s+b\s+i|es\s+bi|esbi)\b", "sbi"),
    (r"\b(?:e\s+m\s+i|emi's|emis)\b", "emi"),
    (r"\b(?:bajaj\s+finserve|bajaj\s+finance|baja\s+finserv)\b", "bajaj"),
    (r"\b(?:volt\s+us|voltage|voltas\s+ac)\b", "voltas ac"),
    (r"\b(?:air\s+tel|air\s+tail|air\s+tell)\b", "airtel"),
    (r"\b(?:jio\s+fibre|geo\s+fiber|jio\s+fiber)\b", "jio"),
    (r"\b(?:tata\s+power|data\s+power)\b", "tatapower"),
    (r"\b(?:tata\s+capital)\b", "tatacapital"),
    (r"\b(?:i\s+c\s+i\s+c\s+i|icy\s+icy)\b", "icici"),
    (r"\b(?:access\s+bank|axes\s+bank)\b", "axis"),
    (r"\b(?:coat\s+up|kodak)\b", "kotak"),
    (r"\b(?:refrigerator|freeze)\b", "fridge"),
    (r"\b(?:television|t\s+v)\b", "tv"),
]

ANAPHORIC_PAY_TOKENS = {
    "pay", "payment", "it", "this", "that", "now", "please", "pls",
    "my", "the", "a", "for", "of", "to", "do", "i", "want", "bill", "emi",
}


def repair_stt_phonetics(norm_text: str) -> str:
    repaired = norm_text
    for pattern, replacement in PHONETIC_STT_REPAIRS:
        repaired = re.sub(pattern, replacement, repaired)
    return re.sub(r"\s+", " ", repaired).strip()


def is_pure_anaphoric_pay(normalized_text: str) -> bool:
    words = normalized_text.split()
    if not words:
        return False
    return all(w in ANAPHORIC_PAY_TOKENS for w in words)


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
    target_lang: str | None = None
    slots: dict[str, Any] = field(default_factory=dict)


class IntentEngine:
    def choose_best_transcript(
        self,
        primary_text: str,
        alternatives: list[str] | None,
        current_state: str,
        bills: list[dict[str, Any]],
        card_emis: list[dict[str, Any]],
        loan_emis: list[dict[str, Any]],
    ) -> str:
        if current_state == "CONFIRMING_PAYMENT" or not alternatives:
            return primary_text

        candidates = [primary_text] + [
            alt for alt in alternatives if alt and alt.strip() and alt != primary_text
        ]
        best_text = primary_text
        best_score = -1

        for idx, candidate in enumerate(candidates):
            parsed = self.parse(candidate, current_state, bills, card_emis, loan_emis)
            score = 0
            if parsed.intent != "NO_INTENT":
                score += 10
            if parsed.biller_query:
                score += 6
            if parsed.item_query:
                score += 6
            if parsed.time_window or parsed.month_query:
                score += 3
            if parsed.choice_index is not None or parsed.pay_amount_type or parsed.target_lang:
                score += 8
            if parsed.unknown_biller:
                score += 4
            if idx == 0:
                score += 1
            if score > best_score:
                best_score = score
                best_text = candidate

        return best_text

    def parse(
        self,
        raw_text: str,
        current_state: str,
        bills: list[dict[str, Any]],
        card_emis: list[dict[str, Any]],
        loan_emis: list[dict[str, Any]],
    ) -> ParsedIntent:
        for pattern, lang_code in LANGUAGE_SWITCH_PATTERNS:
            if pattern.search(raw_text):
                return ParsedIntent(
                    intent="SWITCH_LANGUAGE",
                    normalized_text=normalize_text(raw_text),
                    target_lang=lang_code,
                )

        norm = repair_stt_phonetics(normalize_text(raw_text))
        if not norm:
            return ParsedIntent(intent="NO_INTENT", normalized_text=norm)

        words = norm.split()

        if any(w in words for w in ("cancel", "stop", "abort", "nevermind")):
            return ParsedIntent(intent="CANCEL", normalized_text=norm)

        if current_state in {"CONFIRMING_PAYMENT", "SELECTING_PAY_AMOUNT", "DISAMBIGUATING"} and any(
            w in words for w in ("no", "nope", "nah", "dont")
        ):
            return ParsedIntent(intent="CANCEL", normalized_text=norm)

        if any(w in words for w in ("repeat", "again")):
            return ParsedIntent(intent="REPEAT", normalized_text=norm)

        if "son" in words or "family" in words or "whatsapp" in words:
            return ParsedIntent(intent="ASK_FAMILY", normalized_text=norm)

        if any(re.search(pat, norm) for pat in EXACT_CONFIRM_PATTERNS):
            return ParsedIntent(intent="CONFIRM_PAY", normalized_text=norm)

        if current_state == "CONFIRMING_PAYMENT" and "confirm" in words:
            return ParsedIntent(intent="INVALID_CONFIRM", normalized_text=norm)

        if current_state == "SELECTING_PAY_AMOUNT":
            if "minimum" in norm or "min" in words:
                return ParsedIntent(intent="SELECT_PAY_AMOUNT", normalized_text=norm, pay_amount_type="MINIMUM")
            if "total" in norm or "full" in words:
                return ParsedIntent(intent="SELECT_PAY_AMOUNT", normalized_text=norm, pay_amount_type="TOTAL")

        if current_state == "DISAMBIGUATING":
            choice = self._extract_disambiguation_choice(norm)
            if choice is not None:
                return ParsedIntent(intent="DISAMBIGUATE_CHOICE", normalized_text=norm, choice_index=choice)

        active_keys = {b["biller_key"].lower() for b in bills}
        unknown_biller = self._detect_unknown_biller(norm, active_keys)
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

        if "pay" in words or "payment" in words:
            return ParsedIntent(
                intent="INITIATE_PAY",
                normalized_text=norm,
                biller_query=biller_query,
                unknown_biller=unknown_biller,
                item_query=item_query,
            )

        if "emi" in words or "months" in norm or "remaining" in norm or "instalment" in norm or "installment" in norm or item_query:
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

    def _detect_unknown_biller(self, norm: str, active_keys: set[str]) -> str | None:
        for marker in UNKNOWN_BILLER_MARKERS:
            if marker in norm and marker not in active_keys:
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
            if key in norm:
                return key
            if key == "bescom" and "electricity" in norm:
                return key
            if key == "tatapower" and "tata power" in norm:
                return key
            if key == "airtel" and "postpaid" in norm:
                return key
            if key == "jio" and "broadband" in norm:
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
        words = norm.split()
        keywords = ["samsung", "tv", "lg", "fridge", "voltas", "ac"]
        for kw in keywords:
            if kw in words:
                return kw
        for emi in card_emis:
            for tok in emi["merchant_name"].lower().split():
                if len(tok) > 2 and tok in words:
                    return tok
        for loan in loan_emis:
            for tok in loan["item_name"].lower().split():
                if len(tok) > 2 and tok in words:
                    return tok
        return None

    def _extract_time_window(self, norm: str) -> str | None:
        words = norm.split()
        if "today" in words:
            return "today"
        if "tomorrow" in words:
            return "tomorrow"
        if "this week" in norm or "week" in words:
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
        if "third" in words or "3" in words or "three" in words:
            return 2
        return None