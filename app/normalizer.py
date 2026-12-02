import re
from datetime import date

from app.numberwords import MULTIPLIERS, NUMBER_WORDS, parse_indian_number_words  # noqa: F401

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")

PHRASE_REPLACEMENTS: list[tuple[str, str]] = [
    ("rehne do", " cancel "),
    ("रहने दो", " cancel "),
    ("band karo", " stop "),
    ("बंद करो", " stop "),
    ("parso", " day after tomorrow "),
    ("परसों", " day after tomorrow "),
    ("agle hafte", " next week "),
    ("अगले हफ्ते", " next week "),
    ("వచ్చే వారం", " next week "),
    ("pichle hafte", " last week "),
    ("पिछले हफ्ते", " last week "),
    ("గత వారం", " last week "),
    ("is mahine", " this month "),
    ("इस महीने", " this month "),
    ("ee nela", " this month "),
    ("ఈ నెల", " this month "),
    ("kitna pay", " how much pay "),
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
    ("అవును కన్ఫార్మ్", " confirm pay "),
    ("కన్ఫర్మ్ పే", " confirm pay "),
    ("हाँ कन्फर्म पे", " confirm pay "),
    ("हां कंफर्म पे", " confirm pay "),
    ("haan confirm pay", " confirm pay "),
    ("पहला वाला", " first "),
    ("pehla wala", " first "),
    ("दूसरा वाला", " second "),
    ("dusra wala", " second "),
    ("बड़ा वाला", " bigger "),
    ("bada wala", " bigger "),
    ("పే చేయి", " pay "),
    ("పే చెయ్", " pay "),
    ("पे करो", " pay "),
    ("भर दो", " pay "),
    ("pay chey", " pay "),
    ("pay cheyi", " pay "),
    ("మళ్ళీ చెప్పు", " repeat "),
    ("మళ్లీ చెప్పు", " repeat "),
    ("फिर से", " repeat "),
    ("बंद करो", " cancel "),
    ("मत करो", " cancel "),
    ("ఆపేయ్", " cancel "),
    ("వద్దులే", " cancel "),
]

TOKEN_REPLACEMENTS: dict[str, str] = {
    "vaddu": "not",
    "vaddhu": "not",
    "vaddandi": "not",
    "వద్దండి": "not",
    "వద్దులే": "not",
    "cheyyodu": "not",
    "cheyyodhu": "not",
    "cheyyoddu": "not",
    "cheyyoddhu": "not",
    "cheyoddu": "not",
    "cheyodhu": "not",
    "cheyakandi": "not",
    "cheyyakandi": "not",
    "cheyakoodadu": "not",
    "cheyyakudadu": "not",
    "చెయ్యొద్దు": "not",
    "చేయొద్దు": "not",
    "చెయ్యవద్దు": "not",
    "చేయవద్దు": "not",
    "చేయకండి": "not",
    "చెయ్యకండి": "not",
    "చేయకూడదు": "not",
    "kaadu": "not",
    "kadu": "not",
    "aapu": "stop",
    "aapandi": "stop",
    "aapeyyi": "stop",
    "ఆపండి": "stop",
    "ruko": "stop",
    "रुको": "stop",
    "raddu": "cancel",
    "radd": "cancel",
    "पहला": "first",
    "पहली": "first",
    "pehla": "first",
    "pehli": "first",
    "दूसरा": "second",
    "दूसरी": "second",
    "dusra": "second",
    "dusri": "second",
    "तीसरा": "third",
    "तीसरी": "third",
    "teesra": "third",
    "మొదటిది": "first",
    "మొదటి": "first",
    "రెండవది": "second",
    "రెండవ": "second",
    "రెండో": "second",
    "మూడవది": "third",
    "మూడో": "third",
    "कुल": "total",
    "न्यूनतम": "minimum",
    "కనీసం": "minimum",
    "కనీస": "minimum",
    "ఎంత": "how much",
    "कितना": "how much",
    "कितनी": "how much",
    "kitna": "how much",
    "kitni": "how much",
    "enta": "how much",
    "entha": "how much",
    "ఎప్పుడు": "when",
    "कब": "when",
    "kab": "when",
    "eppudu": "when",
    "ఓటీపీ": "otp",
    "ओटीपी": "otp",
    "nahi": "not",
    "nahin": "not",
    "नहीं": "not",
    "मत": "not",
    "mat": "not",
    "కాదు": "not",
    "నా": "my",
    "naa": "my",
    "मेरा": "my",
    "मेरी": "my",
    "मेरे": "my",
    "mera": "my",
    "meri": "my",
    "అది": "it",
    "ఇది": "it",
    "దాన్ని": "it",
    "దీన్ని": "it",
    "इसे": "it",
    "उसको": "it",
    "మొదటిది": "first",
    "पहला": "first",
    "pehla": "first",
    "రెండవది": "second",
    "दूसरा": "second",
    "dusra": "second",
    "పెద్దది": "bigger",
    "ఈఎంఐ": "emi",
    "ఇఎంఐ": "emi",
    "ఈఎంఐలు": "emi",
    "ईएमआई": "emi",
    "इएमआई": "emi",
    "పెండింగ్": "remaining",
    "బాకీ": "remaining",
    "बचा": "remaining",
    "बचे": "remaining",
    "बाकी": "remaining",
    "bacha": "remaining",
    "bache": "remaining",
    "baki": "remaining",
    "టీవీ": "tv",
    "టివి": "tv",
    "టెలివిజన్": "tv",
    "टीवी": "tv",
    "टिवि": "tv",
    "ఫ్రిడ్జ్": "fridge",
    "ఫ్రిజ్": "fridge",
    "రిఫ్రిజిరేటర్": "fridge",
    "फ्रिज": "fridge",
    "फ्रिज़": "fridge",
    "ఏసీ": "ac",
    "ఏసి": "ac",
    "ఎసి": "ac",
    "एसी": "ac",
    "బిల్లులు": "bills",
    "బిల్స్": "bills",
    "बिल्स": "bills",
    "బిల్లు": "bill",
    "బిల్": "bill",
    "बिल": "bill",
    "చెల్లించు": "pay",
    "కట్టు": "pay",
    "కట్టాలి": "pay",
    "పే": "pay",
    "कट्टू": "pay",
    "भरो": "pay",
    "भर": "pay",
    "पे": "pay",
    "kattu": "pay",
    "bharo": "pay",
    "రేపు": "tomorrow",
    "कल": "tomorrow",
    "kal": "tomorrow",
    "repu": "tomorrow",
    "ఈరోజు": "today",
    "आज": "today",
    "aaj": "today",
    "eroju": "today",
    "కొడుకు": "son",
    "అబ్బాయి": "son",
    "ఫ్యామిలీ": "family",
    "వాట్సాప్": "whatsapp",
    "बेटे": "son",
    "बेटा": "son",
    "फैमिली": "family",
    "व्हाट्सएप": "whatsapp",
    "beta": "son",
    "ప్రింట్": "print",
    "प्रिंट": "print",
    "స్టేట్మెంట్": "statement",
    "స్టేట్‌మెంట్": "statement",
    "स्टेटमेंट": "statement",
    "రద్దు": "cancel",
    "క్యాన్సల్": "cancel",
    "కాన్సల్": "cancel",
    "క్యాన్సిల్": "cancel",
    "కాన్సిల్": "cancel",
    "వద్దు": "cancel",
    "ఆపు": "cancel",
    "कैंसल": "cancel",
    "कैनसल": "cancel",
    "रद्द": "cancel",
    "रोको": "cancel",
    "మళ్ళీ": "repeat",
    "మళ్లీ": "repeat",
    "రిపీట్": "repeat",
    "दोबारा": "repeat",
    "रिपीट": "repeat",
    "హెచ్డిఎఫ్సి": "hdfc",
    "హెచ్‌డిఎఫ్‌సి": "hdfc",
    "एचडीएफसी": "hdfc",
    "ఎస్బిఐ": "sbi",
    "ఎస్‌బిఐ": "sbi",
    "एसबीआई": "sbi",
    "బజాజ్": "bajaj",
    "बजाज": "bajaj",
    "బెస్కామ్": "bescom",
    "కరెంట్": "electricity",
    "बिजली": "electricity",
    "bijli": "electricity",
    "మొత్తం": "total",
    "पूरा": "total",
    "poora": "total",
    "మినిమమ్": "minimum",
    "మినిమం": "minimum",
    "मिनिमम": "minimum",
    "కన్ఫర్మ్": "confirm",
    "కన్ఫార్మ్": "confirm",
    "कन्फर्म": "confirm",
    "कंफर्म": "confirm",
}

def detect_script_language(text: str, default_lang: str = "en") -> str:
    if TELUGU_RE.search(text):
        return "te"
    if DEVANAGARI_RE.search(text):
        return "hi"
    return default_lang if default_lang in {"en", "hi", "te"} else "en"


def normalize_text(text: str) -> str:
    text = re.sub(r"(?i)n['’]t\b", "nt", text)
    cleaned = text.strip().lower()
    cleaned = cleaned.replace("\u200c", "").replace("\u200d", "")
    for src, dst in PHRASE_REPLACEMENTS:
        cleaned = cleaned.replace(src, dst)
    cleaned = re.sub(r"[^\w\s\u0900-\u097F\u0C00-\u0C7F]", " ", cleaned)
    tokens = [TOKEN_REPLACEMENTS.get(tok, tok) for tok in cleaned.split()]
    return re.sub(r"\s+", " ", " ".join(tokens)).strip()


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

_MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"],
    "hi": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई",
           "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
    "te": ["జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జులై",
           "ఆగస్టు", "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్"],
}


def format_spoken_date(iso_date: str, lang: str = "en", today: date | None = None) -> str:
    """'2026-12-02' -> '2 December' (year added only when it is not the current year).

    Raw ISO strings are read out digit by digit by text-to-speech engines, which
    is useless for an older listener.
    """

    try:
        d = date.fromisoformat(iso_date)
    except (TypeError, ValueError):
        return str(iso_date)
    months = _MONTHS.get(lang, _MONTHS["en"])
    text = f"{d.day} {months[d.month - 1]}"
    if today is not None and d.year != today.year:
        text += f" {d.year}"
    return text
