import re

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")

PHRASE_REPLACEMENTS: list[tuple[str, str]] = [
    ("ఎన్ని నెలలు", " how many months "),
    ("कितने महीने", " how many months "),
    ("kitne mahine", " how many months "),
    ("enni months", " how many months "),
    ("enni nelalu", " how many months "),
    ("ఈ వారం", " this week "),
    ("इस हफ्ते", " this week "),
    ("is hafte", " this week "),
    ("ee varam", " this week "),
    ("వచ్చే నెల", " next month "),
    ("अगले महीने", " next month "),
    ("agle mahine", " next month "),
    ("vache nela", " next month "),
    ("అవును కన్ఫర్మ్", " confirm pay "),
    ("हां कन्फर्म पे", " confirm pay "),
    ("haan confirm pay", " confirm pay "),
    ("మొదటిది", " first "),
    ("पहला वाला", " first "),
    ("pehla wala", " first "),
    ("pehla", " first "),
    ("రెండవది", " second "),
    ("दूसरा वाला", " second "),
    ("dusra wala", " second "),
    ("dusra", " second "),
    ("పెద్దది", " bigger "),
    ("बड़ा वाला", " bigger "),
    ("bada wala", " bigger "),
    ("ఈఎంఐ", " emi "),
    ("ईएमआई", " emi "),
    ("పెండింగ్", " remaining "),
    ("బాకీ", " remaining "),
    ("बचा", " remaining "),
    ("बचे", " remaining "),
    ("बाकी", " remaining "),
    ("bacha", " remaining "),
    ("bache", " remaining "),
    ("baki", " remaining "),
    ("టీవీ", " tv "),
    ("टीवी", " tv "),
    ("ఫ్రిడ్జ్", " fridge "),
    ("फ्रिज", " fridge "),
    ("ఏసీ", " ac "),
    ("एसी", " ac "),
    ("బిల్లులు", " bills "),
    ("బిల్లు", " bill "),
    ("बिल", " bill "),
    ("చెల్లించు", " pay "),
    ("కట్టు", " pay "),
    ("कट्टू", " pay "),
    ("भरो", " pay "),
    ("भर", " pay "),
    ("पे करो", " pay "),
    ("pay chey", " pay "),
    ("kattu", " pay "),
    ("bharo", " pay "),
    ("రేపు", " tomorrow "),
    ("कल", " tomorrow "),
    ("kal", " tomorrow "),
    ("repu", " tomorrow "),
    ("ఈరోజు", " today "),
    ("आज", " today "),
    ("aaj", " today "),
    ("eroju", " today "),
    ("కొడుకు", " son "),
    ("అబ్బాయి", " son "),
    ("बेटे", " son "),
    ("बेटा", " son "),
    ("beta", " son "),
    ("స్కామ్", " scam "),
    ("नकली", " scam "),
    ("ఫేక్", " scam "),
    ("ప్రింట్", " print "),
    ("प्रिंट", " print "),
    ("స్టేట్మెంట్", " statement "),
    ("स्टेटमेंट", " statement "),
    ("రద్దు", " cancel "),
    ("कैंसल", " cancel "),
    ("మళ్ళీ", " repeat "),
    ("दोबारा", " repeat "),
    ("హెచ్డిఎఫ్సి", " hdfc "),
    ("एचडीएफसी", " hdfc "),
    ("ఎస్బిఐ", " sbi "),
    ("एसबीआई", " sbi "),
    ("బజాజ్", " bajaj "),
    ("बजाज", " bajaj "),
    ("బెస్కామ్", " bescom "),
    ("కరెంట్", " electricity "),
    ("बिजली", " electricity "),
    ("bijli", " electricity "),
    ("మొత్తం", " total "),
    ("पूरा", " total "),
    ("poora", " total "),
    ("మినిమమ్", " minimum "),
    ("मिनिमम", " minimum "),
]

NUMBER_WORDS: dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "bees": 20, "tees": 30, "chalis": 40, "pachas": 50, "saath": 60,
    "sattar": 70, "assi": 80, "nabbe": 90,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "छह": 6, "सात": 7,
    "आठ": 8, "नौ": 9, "दस": 10, "पचास": 50,
    "okati": 1, "rendu": 2, "moodu": 3, "nalugu": 4, "aidu": 5, "aaru": 6,
    "edu": 7, "enimidi": 8, "tommidi": 9, "padi": 10, "yabhai": 50,
    "ఒకటి": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6,
    "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10, "యాభై": 50,
}

MULTIPLIERS: dict[str, int] = {
    "hundred": 100, "sau": 100, "सौ": 100, "vanda": 100, "vandalu": 100, "వంద": 100, "వందలు": 100,
    "thousand": 1000, "hazaar": 1000, "hazar": 1000, "हजार": 1000, "हज़ार": 1000,
    "veyyi": 1000, "vela": 1000, "velu": 1000, "వెయ్యి": 1000, "వేల": 1000, "వేలు": 1000,
    "lakh": 100000, "lakhs": 100000, "लाख": 100000, "laksha": 100000, "లక్ష": 100000, "లక్షలు": 100000,
    "crore": 10000000, "करोड़": 10000000, "koti": 10000000, "కోటి": 10000000,
}


def detect_script_language(text: str, default_lang: str = "en") -> str:
    if TELUGU_RE.search(text):
        return "te"
    if DEVANAGARI_RE.search(text):
        return "hi"
    return default_lang if default_lang in {"en", "hi", "te"} else "en"


def normalize_text(text: str) -> str:
    cleaned = text.strip().lower()
    for src, dst in PHRASE_REPLACEMENTS:
        cleaned = cleaned.replace(src, dst)
    cleaned = re.sub(r"[^\w\s\u0900-\u097F\u0C00-\u0C7F]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def parse_indian_number_words(text: str) -> int | None:
    tokens = re.findall(r"[\w\u0900-\u097F\u0C00-\u0C7F]+", text.lower())
    total = 0
    current = 0
    matched_any = False

    for tok in tokens:
        if tok.isdigit():
            current += int(tok)
            matched_any = True
        elif tok in NUMBER_WORDS:
            current += NUMBER_WORDS[tok]
            matched_any = True
        elif tok in MULTIPLIERS:
            mult = MULTIPLIERS[tok]
            if current == 0:
                current = 1
            if mult >= 1000:
                total += current * mult
                current = 0
            else:
                current *= mult
            matched_any = True
        else:
            if matched_any:
                break

    if not matched_any:
        return None
    return total + current


def format_indian_digits(amount: int) -> str:
    s = str(abs(int(amount)))
    if len(s) <= 3:
        return s
    last3 = s[-3:]
    rest = s[:-3]
    parts = []
    while len(rest) > 2:
        parts.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        parts.append(rest)
    parts.reverse()
    return ",".join(parts) + "," + last3


def amount_to_spoken_words(amount: int, lang: str = "en") -> str:
    formatted = format_indian_digits(amount)
    if lang == "hi":
        return f"{formatted} रुपये"
    if lang == "te":
        return f"{formatted} రూపాయలు"
    return f"{formatted} rupees"