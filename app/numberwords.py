"""Spoken-number parsing for Indian English, Hinglish, Hindi (Devanagari) and Telugu.

The parser is deliberately strict: if it meets a token that looks like part of a
number but is not in its tables it returns ``None`` instead of silently
dropping that token (the old version turned "pachees hazaar" into 1000).
"""

from __future__ import annotations

import re
from fractions import Fraction

_TOKEN_RE = re.compile(r"[\w\u0900-\u097F\u0C00-\u0C7F]+")

_ENGLISH = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90,
}

# Hindi / Hinglish, romanised (spellings vary a lot; the common ones are listed).
_HINDI_ROMAN_LIST = (
    "ek do teen char paanch chhah saat aath nau das "
    "gyarah barah terah chaudah pandrah solah satrah atharah unnis bees "
    "ikkis baais teis chaubis pachchis chhabbis sattais atthais unattis tees "
    "ikattis battis taintis chauntis paintis chhattis saintis adtis unchalis chalis "
    "iktalis bayalis taintalis chavalis paintalis chhiyalis saintalis adtalis unchas pachas "
    "ikyavan bavan tirpan chauvan pachpan chhappan sattavan atthavan unsath saath "
    "iksath baasath tirsath chausath painsath chhiyasath sadsath adsath unhattar sattar "
    "ikhattar bahattar tihattar chauhattar pachhattar chhihattar satattar athattar unnasi assi "
    "ikyasi bayasi tirasi chaurasi pachasi chhiyasi sattasi atthasi navasi nabbe "
    "ikyanve baanve tiranve chauranve pachanve chhiyanve sattanve atthanve ninyanve"
).split()
_HINDI_ROMAN = {w: i + 1 for i, w in enumerate(_HINDI_ROMAN_LIST)}
_HINDI_ROMAN.update(
    {
        "chaar": 4, "panch": 5, "chhe": 6, "che": 6, "chhai": 6, "pachees": 25,
        "pacchis": 25, "pachchees": 25, "unees": 19, "chalees": 40, "pachaas": 50,
        "sattar": 70, "nabbe": 90, "assee": 80, "bavan": 52,
        "unatis": 29, "tees": 30, "chaalis": 40, "pachpan": 55,
    }
)

_HINDI_DEVANAGARI_LIST = (
    "एक दो तीन चार पांच छह सात आठ नौ दस "
    "ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस "
    "इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस "
    "इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस "
    "इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास "
    "इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ "
    "इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर "
    "इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी "
    "इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे "
    "इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे"
).split()
_HINDI_DEVANAGARI = {w: i + 1 for i, w in enumerate(_HINDI_DEVANAGARI_LIST)}
_HINDI_DEVANAGARI.update({"पाँच": 5, "छः": 6, "पन्द्रह": 15, "छ": 6})

# Telugu romanised; 21-99 are spoken as tens + unit ("iravai aidu" = 25).
_TELUGU_ROMAN = {
    "okati": 1, "rendu": 2, "moodu": 3, "mudu": 3, "nalugu": 4, "aidu": 5,
    "ayidu": 5, "aaru": 6, "edu": 7, "enimidi": 8, "tommidi": 9, "padi": 10,
    "padakondu": 11, "pannendu": 12, "padamoodu": 13, "padinalugu": 14,
    "padihenu": 15, "padahaaru": 16, "padihedu": 17, "paddenimidi": 18,
    "pantommidi": 19, "iravai": 20, "muppai": 30, "nalabhai": 40, "yabhai": 50,
    "aravai": 60, "debbai": 70, "enabhai": 80, "tombhai": 90,
}
_TELUGU_SCRIPT = {
    "ఒకటి": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6,
    "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10, "పదకొండు": 11,
    "పన్నెండు": 12, "పదమూడు": 13, "పద్నాలుగు": 14, "పదిహేను": 15,
    "పదహారు": 16, "పదిహేడు": 17, "పద్దెనిమిది": 18, "పంతొమ్మిది": 19,
    "ఇరవై": 20, "ముప్పై": 30, "నలభై": 40, "యాభై": 50, "అరవై": 60,
    "డెబ్బై": 70, "ఎనభై": 80, "తొంభై": 90,
}

NUMBER_WORDS: dict[str, int] = {}
for _table in (_ENGLISH, _HINDI_ROMAN, _HINDI_DEVANAGARI, _TELUGU_ROMAN, _TELUGU_SCRIPT):
    NUMBER_WORDS.update({k.strip(): v for k, v in _table.items()})

# Fractional prefixes used before a multiplier: "dedh lakh" = 1.5 lakh.
_FRACTION_WORDS = {
    "dedh": Fraction(3, 2), "डेढ़": Fraction(3, 2), "डेढ": Fraction(3, 2),
    "dhai": Fraction(5, 2), "dhaai": Fraction(5, 2), "ढाई": Fraction(5, 2),
    "sava": Fraction(5, 4), "sawa": Fraction(5, 4), "सवा": Fraction(5, 4),
}
# "sade teen sau" = 3.5 * 100.
_HALF_PREFIX = {"sade", "saade", "साढ़े", "साढे"}

MULTIPLIERS: dict[str, int] = {
    "hundred": 100, "sau": 100, "सौ": 100, "vanda": 100, "vandalu": 100,
    "వంద": 100, "వందలు": 100,
    "thousand": 1000, "hazaar": 1000, "hazar": 1000, "हजार": 1000, "हज़ार": 1000,
    "veyyi": 1000, "veylu": 1000, "vela": 1000, "velu": 1000, "వెయ్యి": 1000,
    "వేల": 1000, "వేలు": 1000,
    "lakh": 100000, "lakhs": 100000, "लाख": 100000, "laksha": 100000,
    "లక్ష": 100000, "లక్షలు": 100000,
    "crore": 10000000, "करोड़": 10000000, "करोड": 10000000, "koti": 10000000,
    "కోటి": 10000000,
}

# Words that may sit inside a number phrase without changing it.
_NEUTRAL = {"and", "rupees", "rupaye", "rupay", "rs", "inr", "రూపాయలు", "रुपये", "रुपए"}


def parse_indian_number_words(text: str) -> int | None:
    """Return the integer spoken in ``text`` or ``None``.

    Digits ("2,500" is read as 2 and 500 by the tokenizer, so callers that
    already have digits should not use this function) and number words may be
    mixed.  Returns ``None`` when no number is found, or when an unrecognised
    token appears *inside* a number phrase.
    """

    tokens = _TOKEN_RE.findall(text.lower())
    total = Fraction(0)
    current = Fraction(0)
    pending_fraction: Fraction | None = None
    half_pending = False
    started = False
    ended = False

    for tok in tokens:
        known = (
            tok.isdigit()
            or tok in NUMBER_WORDS
            or tok in MULTIPLIERS
            or tok in _FRACTION_WORDS
            or tok in _HALF_PREFIX
            or tok in _NEUTRAL
        )
        if not known:
            if started:
                ended = True
            continue
        if ended:
            # A number phrase resumed after a gap: ambiguous, refuse.
            return None
        if tok in _NEUTRAL:
            continue
        started = True
        if tok.isdigit():
            current += int(tok)
        elif tok in NUMBER_WORDS:
            value = NUMBER_WORDS[tok]
            if half_pending:
                current += Fraction(value) + Fraction(1, 2)
                half_pending = False
            else:
                current += value
        elif tok in _FRACTION_WORDS:
            pending_fraction = _FRACTION_WORDS[tok]
        elif tok in _HALF_PREFIX:
            half_pending = True
        else:  # multiplier
            mult = MULTIPLIERS[tok]
            base = current
            if pending_fraction is not None:
                base = pending_fraction if current == 0 else current * pending_fraction
                pending_fraction = None
            elif base == 0:
                base = Fraction(1)
            if mult >= 1000:
                total += base * mult
                current = Fraction(0)
            else:
                current = base * mult

    if not started:
        return None
    if pending_fraction is not None or half_pending:
        return None
    result = total + current
    return int(round(result))
