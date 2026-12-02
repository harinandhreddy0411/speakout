import re
from dataclasses import dataclass, field
from typing import Any

from app.normalizer import normalize_text
from app.numberwords import parse_indian_number_words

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

# A spoken confirmation is accepted only when the WHOLE utterance is the phrase
# (plus harmless filler).  "do not confirm pay" or "I will confirm pay later"
# must never open a payment handoff.
CONFIRM_CORE = {"confirm", "pay", "payment", "now"}
CONFIRM_FILLER = {"yes", "yeah", "yep", "please", "pls", "ok", "okay", "haan", "han", "ji", "sir"}
CONFIRM_TRIGGER = {"pay", "payment", "now", "yes", "yeah", "yep", "haan", "han"}
def contains_word(text: str, phrase: str, allow_bank_suffix: bool = False) -> bool:
    """Whole-word (or whole-phrase) match, so 'lic' never fires inside 'public'.

    With allow_bank_suffix, 'hdfcbank' also counts as 'hdfc' (people say both).
    """

    suffix = "(?:bank)?" if allow_bank_suffix else ""
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}{suffix}(?![a-z0-9])", text) is not None


CONFIRM_LEAD_FILLERS = {"yes", "yeah", "haan", "ok", "okay", "please", "pls", "ji"}
CONFIRM_TRAIL_FILLERS = {"please", "pls", "ji"}


def is_exact_confirm(norm_text: str) -> bool:
    """True only when the WHOLE utterance is a confirmation, e.g. 'Confirm pay' or 'yes confirm'.

    A longer sentence that merely contains the words ('should I confirm pay now?',
    'I do not confirm payment') is NOT a confirmation.
    """

    words = norm_text.split()
    if not words or any(w in NEGATIONS for w in words):
        return False
    lead = 0
    while lead < len(words) and words[lead] in CONFIRM_LEAD_FILLERS:
        lead += 1
    rest = words[lead:]
    while rest and rest[-1] in CONFIRM_TRAIL_FILLERS:
        rest = rest[:-1]
    if rest in (["confirm", "pay"], ["confirm", "payment"], ["confirm", "now"]):
        return True
    return rest == ["confirm"] and lead > 0 and words[0] in {"yes", "yeah", "haan"}


NEGATIONS = {"no", "nope", "nah", "not", "never", "dont", "cant", "wont", "dont't", "cannot"}
QUESTION_RE = re.compile(r"\b(?:how much|what is|what s|whats|when|which|how many)\b")
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DETECT_BARE_NUMBER_FILLER = {"number", "option", "wala", "vala", "no", "num", "item"}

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
        word_set = set(words)

        if word_set & {"cancel", "stop", "abort", "nevermind"}:
            return ParsedIntent(intent="CANCEL", normalized_text=norm)

        negated = bool(word_set & NEGATIONS)
        # "payment cheyyodhu" / "payment mat karo" / "don't pay": a negated payment is a cancel in
        # any state, never a new payment request.
        if negated and word_set & {"pay", "payment", "confirm"}:
            return ParsedIntent(intent="CANCEL", normalized_text=norm)
        # While money is about to move any negation means "do not pay".
        if current_state == "CONFIRMING_PAYMENT" and negated:
            return ParsedIntent(intent="CANCEL", normalized_text=norm)
        # In the other waiting states a bare "no" cancels, but "no, the fridge"
        # is a correction and must be processed as one.
        if current_state in {"SELECTING_PAY_AMOUNT", "DISAMBIGUATING"} and negated and len(words) <= 2:
            return ParsedIntent(intent="CANCEL", normalized_text=norm)

        if word_set & {"repeat", "again"}:
            return ParsedIntent(intent="REPEAT", normalized_text=norm)

        if word_set & {"son", "family", "whatsapp"}:
            return ParsedIntent(intent="ASK_FAMILY", normalized_text=norm)

        if is_exact_confirm(norm):
            return ParsedIntent(intent="CONFIRM_PAY", normalized_text=norm)

        if current_state == "CONFIRMING_PAYMENT" and "confirm" in word_set:
            return ParsedIntent(intent="INVALID_CONFIRM", normalized_text=norm)

        if current_state == "SELECTING_PAY_AMOUNT":
            if "minimum" in word_set or "min" in word_set:
                return ParsedIntent(intent="SELECT_PAY_AMOUNT", normalized_text=norm, pay_amount_type="MINIMUM")
            if "total" in word_set or "full" in word_set:
                return ParsedIntent(intent="SELECT_PAY_AMOUNT", normalized_text=norm, pay_amount_type="TOTAL")

        active_keys = {b["biller_key"].lower() for b in bills}
        unknown_biller = self._detect_unknown_biller(norm, active_keys)
        biller_query = self._extract_known_biller(norm, bills, loan_emis)
        item_query = self._extract_item(norm, card_emis, loan_emis)
        time_window = self._extract_time_window(norm)
        month_query = self._extract_month(norm)

        if current_state == "DISAMBIGUATING":
            new_topic = bool(word_set & {"pay", "payment", "bill", "bills", "due", "print", "statement", "pdf"})
            if not new_topic:
                # Naming the item wins over counting words: "the LG one" is the
                # LG EMI, not "one" = first.
                if item_query or biller_query:
                    return ParsedIntent(
                        intent="DISAMBIGUATE_CHOICE",
                        normalized_text=norm,
                        biller_query=biller_query,
                        item_query=item_query,
                    )
                choice = self._extract_disambiguation_choice(norm, words)
                if choice is not None:
                    return ParsedIntent(intent="DISAMBIGUATE_CHOICE", normalized_text=norm, choice_index=choice)
                if word_set & {"other", "another", "bigger", "larger", "smaller", "bada", "chota"}:
                    # Both EMIs can look identical by amount; never guess.
                    return ParsedIntent(intent="DISAMBIGUATE_CHOICE", normalized_text=norm)

        if word_set & {"print", "statement", "statements", "pdf"}:
            return ParsedIntent(
                intent="PRINT_STATEMENT",
                normalized_text=norm,
                biller_query=biller_query,
                unknown_biller=unknown_biller,
                month_query=month_query,
            )

        if "pay" in word_set or "payment" in word_set:
            # "How much do I have to pay for HDFC?" is a question, not an order.
            if QUESTION_RE.search(norm) and words[0] not in {"pay", "payment"}:
                if item_query:
                    return ParsedIntent(
                        intent="QUERY_EMI",
                        normalized_text=norm,
                        biller_query=biller_query,
                        unknown_biller=unknown_biller,
                        item_query=item_query,
                    )
                return ParsedIntent(
                    intent="QUERY_BILLS_DUE",
                    normalized_text=norm,
                    biller_query=biller_query,
                    unknown_biller=unknown_biller,
                    time_window=time_window,
                )
            return ParsedIntent(
                intent="INITIATE_PAY",
                normalized_text=norm,
                biller_query=biller_query,
                unknown_biller=unknown_biller,
                item_query=item_query,
            )

        if (
            word_set & {"emi", "emis"}
            or word_set & {"months", "month"}
            or "remaining" in word_set
            or "instalment" in word_set
            or "installment" in word_set
            or item_query
        ):
            return ParsedIntent(
                intent="QUERY_EMI",
                normalized_text=norm,
                biller_query=biller_query,
                unknown_biller=unknown_biller,
                item_query=item_query,
            )

        if word_set & {"bill", "bills", "due", "overdue"} or biller_query or unknown_biller:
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
            # Whole-word match: "lic" must not fire inside "policy" or "public".
            if contains_word(norm, marker, True) and marker not in active_keys:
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
            if contains_word(norm, key, True):
                return key
            if key == "bescom" and "electricity" in norm:
                return key
            if key == "tatapower" and contains_word(norm, "tata power"):
                return key
            if key == "airtel" and "postpaid" in norm:
                return key
            if key == "jio" and "broadband" in norm:
                return key
        for loan in loan_emis:
            lender_first = loan["lender_name"].lower().split()[0]
            # Speech repair turns "Tata Capital" into "tatacapital", so accept both forms.
            lender_compound = "".join(loan["lender_name"].lower().split())
            tokens = norm.split()
            if lender_first in tokens or lender_compound in tokens:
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
        """Return a window code the state machine can resolve exactly.

        Codes: today, tomorrow, day_after_tomorrow, this_week, next_week,
        weekend, overdue, past, this_month, next_month, weekday:<0-6>, month:<1-12>.
        ``past`` means the user asked about something that already happened
        (the app must say it cannot answer, not guess).
        """

        words = norm.split()
        wset = set(words)
        if "day after tomorrow" in norm:
            return "day_after_tomorrow"
        if "yesterday" in wset or "last week" in norm or "last month" in norm or "previous month" in norm:
            return "past"
        if wset & {"overdue", "missed"} or "past due" in norm or re.search(r"\blate\b(?!\s+(?:fee|fees|charge|charges|payment))", norm):
            return "overdue"
        if "today" in wset:
            return "today"
        if "tomorrow" in wset:
            return "tomorrow"
        if "weekend" in wset:
            return "weekend"
        if "next week" in norm:
            return "next_week"
        if "this week" in norm or "coming week" in norm or "in a week" in norm or "within a week" in norm or "next 7 days" in norm or "next seven days" in norm:
            return "this_week"
        if "next month" in norm:
            return "next_month"
        if "this month" in norm:
            return "this_month"
        for idx, name in enumerate(WEEKDAYS):
            if name in wset:
                return f"weekday:{idx}"
        for idx, name in enumerate(MONTH_NAMES):
            if name in wset:
                return f"month:{idx + 1}"
        if "week" in wset:
            return "this_week"
        return None

    def _extract_month(self, norm: str) -> str | None:
        for m in MONTH_NAMES:
            if re.search(rf"\b{m}\b", norm):
                return m.capitalize()
        return None

    def _extract_disambiguation_choice(self, norm: str, words: list[str] | None = None) -> int | None:
        """Ordinal / counting answers to "which one?".

        Ordinals are checked first.  Bare counting words ("one", "do", "రెండు")
        are accepted only in a very short utterance so that "the LG one" or
        "the one with the fridge" can never be read as "first".
        """

        words = words or norm.split()
        wset = set(words)
        if wset & {"other", "another", "bigger", "larger", "smaller", "bada", "chota", "cheaper"}:
            return None  # a comparison, not a count: the caller must ask again
        for ordinal, idx in (("first", 0), ("1st", 0), ("second", 1), ("2nd", 1), ("third", 2), ("3rd", 2)):
            if ordinal in wset:
                return idx
        if "last" in wset:
            return -1  # resolved against the candidate list by the caller
        content = [w for w in words if w not in DETECT_BARE_NUMBER_FILLER]
        if 0 < len(content) <= 2:
            number = parse_indian_number_words(" ".join(content))
            if number is not None and 1 <= number <= 9:
                return number - 1
        return None
