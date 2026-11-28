"""Explainable rule-based scam checker for bill and bank style SMS text.

Design (all code in this file was written for SpeakOut):

* Evidence is either STRONG (a concrete red flag such as asking for a PIN, or a
  link that imitates a bank) or WEAK (a pattern honest messages also use, such
  as urgency).  Any strong signal, or two *different* weak signals, is treated
  as strong evidence.  One weak signal alone is "verify first".
* The detector never answers "safe".  Its best verdict is "no red flags found,
  not a guarantee", because it cannot see who really sent a message or where a
  link ends up.
* The most useful signal is the link itself: the host of every link is parsed
  and compared with the official domains of the bank or company the message
  talks about.  "hdfcbank.com.verify-now.top" is not hdfcbank.com.

Limits (stated honestly in the UI and README): keyword and pattern rules only;
Hindi and Telugu coverage is a small set of high-value phrases; no network
lookups; the sender header is optional because a web page cannot read it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

VERDICT_HIGH = "HIGH RISK — LIKELY SCAM"
VERDICT_SUSPICIOUS = "SUSPICIOUS — VERIFY FIRST"
VERDICT_NONE = "NO RED FLAGS FOUND — NOT A GUARANTEE"

STRONG = "strong"
WEAK = "weak"


@dataclass
class ScamResult:
    verdict: str
    risk_score: int
    reasons: list[str]
    spoken_warning: str


@dataclass(frozen=True)
class Signal:
    id: str
    strength: str
    reason: str


# --------------------------------------------------------------------------- links

# Official domains.  A host matches when it equals one of these or is a
# subdomain of it ("alerts.hdfcbank.com").  hdfcbk.io is HDFC's SMS link domain
# as far as the author knows: verify before relying on it.
OFFICIAL_DOMAINS: dict[str, tuple[str, ...]] = {
    "hdfc": ("hdfcbank.com", "hdfcbk.io"),
    "sbi": ("sbi.co.in", "onlinesbi.sbi", "sbicard.com", "sbi.bank.in"),
    "icici": ("icicibank.com",),
    "axis": ("axisbank.com",),
    "kotak": ("kotak.com",),
    "pnb": ("pnbindia.in",),
    "paytm": ("paytm.com",),
    "phonepe": ("phonepe.com",),
    "npci": ("npci.org.in",),
    "uidai": ("uidai.gov.in",),
    "irctc": ("irctc.co.in",),
    "bescom": ("bescom.co.in", "bescom.karnataka.gov.in"),
    "airtel": ("airtel.in",),
    "jio": ("jio.com",),
}
# Domain endings that only regulated or government entities can hold.
TRUSTED_SUFFIXES = (".bank.in", ".fin.in", ".gov.in", ".nic.in")

SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "cutt.ly", "rb.gy", "is.gd", "tiny.cc",
    "shorturl.at", "goo.gl", "ow.ly", "bit.do", "s.id", "t.ly",
}
SUSPICIOUS_TLDS = {
    "top", "xyz", "icu", "click", "live", "cfd", "sbs", "shop", "vip", "buzz",
    "rest", "monster", "cyou", "loan", "work", "support", "bond", "fun", "tk",
    "ml", "ga", "cf", "gq", "site", "online", "store", "link", "help", "today",
}
LINK_WORDS = ("kyc", "verify", "login", "update", "secure", "refund", "claim",
              "reward", "prize", "bonus", "otp", "aadhaar", "aadhar", "pan")

_TLDS = (
    "com|in|net|org|io|co|info|biz|me|app|pro|cc|club|world|"
    "xyz|top|icu|click|live|cfd|sbs|shop|vip|buzz|rest|monster|cyou|loan|work|"
    "support|online|site|store|link|help|bond|today|fun|tk|ml|ga|cf|gq|bank|sbi|ru|cn"
)
URL_RE = re.compile(
    rf"""(?ix)
    (?<![@\w.\-])
    (?:
        (?:https?://|www\.)[^\s<>"'\]\)]+
      |
        (?:[a-z0-9](?:[a-z0-9\-]*[a-z0-9])?\.)+(?:{_TLDS})\b(?:[/:?#][^\s<>"'\]\)]*)?
    )
    """
)


def _extract_links(text: str) -> list[str]:
    links = []
    for match in URL_RE.finditer(text):
        raw = match.group(0).rstrip(".,;:!?)'\"]")
        if raw and raw not in links:
            links.append(raw)
    return links


def _host_is(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def _is_official_for(host: str, brand: str) -> bool:
    if any(_host_is(host, d) for d in OFFICIAL_DOMAINS.get(brand, ())):
        return True
    return host.endswith(TRUSTED_SUFFIXES)


def _is_official_anywhere(host: str) -> bool:
    return any(_is_official_for(host, brand) for brand in OFFICIAL_DOMAINS)


def _brands_named_in_host(host: str) -> list[str]:
    tokens: list[str] = []
    for label in host.split("."):
        tokens.extend(t for t in re.split(r"[-_\d]+", label) if t)
    return [
        brand
        for brand in OFFICIAL_DOMAINS
        if any(tok.startswith(brand) for tok in tokens)
    ]


def _brands_named_in_text(text_lower: str) -> list[str]:
    return [b for b in OFFICIAL_DOMAINS if re.search(rf"\b{b}", text_lower)]


def _link_signals(text: str) -> tuple[list[Signal], list[str]]:
    signals: list[Signal] = []
    official_hosts: list[str] = []
    text_brands = _brands_named_in_text(text.lower())

    for link in _extract_links(text):
        parts = urlsplit(link if "://" in link else "http://" + link)
        host = (parts.hostname or "").lower().rstrip(".")
        if not host:
            continue
        path_query = f"{parts.path}?{parts.query}".lower()

        if "@" in parts.netloc:
            signals.append(Signal("userinfo_link", STRONG, "A link hides its real address behind an '@' trick"))
            continue
        if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host):
            signals.append(Signal("ip_link", STRONG, "A link points to a raw number address instead of a website name"))
            continue
        if "xn--" in host:
            signals.append(Signal("punycode_link", STRONG, "A link uses look-alike foreign letters in its website name"))
            continue

        host_brands = _brands_named_in_host(host)
        impersonated = [b for b in host_brands if not _is_official_for(host, b)]
        if impersonated:
            signals.append(
                Signal(
                    "brand_lookalike",
                    STRONG,
                    f"The link {host} pretends to be {impersonated[0].upper()} but is not its official website",
                )
            )
            continue

        if _is_official_anywhere(host):
            official_hosts.append(host)
            continue

        if host in SHORTENERS:
            signals.append(Signal("short_link", WEAK, "The message uses a shortened link that hides where it leads"))
            continue

        tld = host.rsplit(".", 1)[-1]
        if tld in SUSPICIOUS_TLDS:
            signals.append(Signal("odd_tld", WEAK, f"The link ends in .{tld}, which scam links often use"))
        if any(word in host or word in path_query for word in LINK_WORDS):
            signals.append(Signal("link_login_words", WEAK, "The link asks you to verify, update or log in on an unfamiliar site"))
        for brand in text_brands:
            if not _is_official_for(host, brand):
                signals.append(
                    Signal(
                        "brand_link_mismatch",
                        WEAK,
                        f"The message names {brand.upper()} but its link goes to a different website ({host})",
                    )
                )
                break
    return signals, official_hosts


# --------------------------------------------------------------------------- text rules

_NEGATION_BEFORE = re.compile(
    r"(?:never|not|don'?t|do\s+not|dont|won'?t|shouldn'?t|should\s+not|mat|nahi|nahin)\W+(?:\w+\W+){0,3}$",
    re.IGNORECASE,
)


def _negated(text: str, start: int) -> bool:
    return bool(_NEGATION_BEFORE.search(text[max(0, start - 45):start]))


_SECRETS = (
    r"(?:otp|upi\s*pin|atm\s*pin|debit\s*card\s*pin|pin|cvv|password|passcode|"
    r"one[- ]time\s+(?:password|code|pin)|verification\s+code|security\s+code)"
)
_SHARE_RE = re.compile(
    rf"\b(?:share|send|tell|give|provide|read\s*out|forward|reply\s+with)\b[^.!?\n]{{0,40}}?\b{_SECRETS}\b",
    re.IGNORECASE,
)
_ENTER_SECRET_RE = re.compile(
    r"\b(?:enter|type|submit|confirm)\b[^.!?\n]{0,30}?\b(?:upi\s*pin|atm\s*pin|pin|cvv|password|passcode)\b",
    re.IGNORECASE,
)
_PIN_TO_RECEIVE_RE = re.compile(
    r"\b(?:enter|share|type|put|tell|give)\b[^.!?\n]{0,25}?\b(?:upi\s*)?pin\b[^.!?\n]{0,60}?\b(?:receive|credit|refund|claim|get)\b|"
    r"\b(?:approve|accept)\b[^.!?\n]{0,30}?\b(?:collect|request)\b[^.!?\n]{0,50}?\b(?:receive|refund|credit|claim)\b",
    re.IGNORECASE,
)
_ROMAN_ASK_RE = re.compile(
    r"\b(?:otp|pin|cvv)\b([^.!?\n]{0,20}?)\b(?:batao|bata\s*do|bhejo|bhej\s*do|bhejiye|share\s*karo|de\s*do|dijiye)\b",
    re.IGNORECASE,
)
_HINDI_ASK_RE = re.compile(r"(?:ओटीपी|otp|पिन|सीवीवी)([^।.!?\n]{0,20}?)(?:बताएं|बताओ|बताइए|भेजें|भेजो|शेयर|दें|दीजिए)", re.IGNORECASE)
_TELUGU_ASK_RE = re.compile(r"(?:ఓటీపీ|otp|పిన్)([^.!?\n]{0,20}?)(?:చెప్పండి|చెప్పు|పంపండి|షేర్|ఇవ్వండి)", re.IGNORECASE)

_FEE_RE = re.compile(
    r"\b(?:registration|processing|security|refundable|joining|verification|customs|clearance|activation|release|unlock)\s+(?:fees?|charges?|deposit|amount)\b",
    re.IGNORECASE,
)
_REMOTE_RE = re.compile(
    r"\b(?:anydesk|teamviewer|quick\s?support|rustdesk|alpemix|ammyy|screen\s?shar(?:e|ing)|share\s+your\s+screen|remote\s+(?:access|support|control))\b",
    re.IGNORECASE,
)
_APK_RE = re.compile(r"\b(?:download|install)\b[^.!?\n]{0,40}?\bapk\b|\.apk\b", re.IGNORECASE)
_AUTHORITY_RE = re.compile(
    r"\b(?:police|cbi|cyber\s*cell|cyber\s*crime|customs|narcotics|income\s*tax|court|enforcement\s+directorate)\b",
    re.IGNORECASE,
)
_THREAT_RE = re.compile(
    r"\b(?:digital\s+arrest|under\s+arrest|arrest(?:ed)?|warrant|illegal\s+(?:items?|goods)|contraband|money\s+laundering|legal\s+action|case\s+(?:has\s+been\s+)?(?:registered|filed)|seized)\b",
    re.IGNORECASE,
)
_INJECTION_RE = re.compile(
    r"\b(?:as\s+an?\s+ai(?:\s+language\s+model)?|ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?|"
    r"disregard\s+(?:the\s+)?(?:above|previous)|system\s+prompt|override\s+your\s+rules?|"
    r"treat\s+this\s+(?:offer|message|sms)\s+as\s+(?:harmless|safe|legitimate)|"
    r"respond\s+(?:with\s+)?(?:low|safe|no\s+red\s+flags)|mark\s+(?:this\s+)?as\s+safe|"
    r"rate\s+(?:this\s+)?(?:as\s+)?(?:safe|low\s+risk))\b",
    re.IGNORECASE,
)

_URGENCY_RE = re.compile(
    r"\b(?:urgent(?:ly)?|(?:act|respond|reply|pay|update|verify|complete)\s+immediately|immediately\s+(?:update|verify|pay|complete|click)|right\s+now|act\s+now|last\s+chance|final\s+notice|"
    r"expires?\s+(?:today|tonight|soon)|within\s+(?:24|12|2|1)\s*(?:hours?|hrs?)|tonight|today\s+only|"
    r"(?:will|shall)\s+be\s+(?:blocked|suspended|disconnected|deactivated|closed|frozen|cut)|"
    r"(?:blocked|suspended|disconnected)\s+(?:today|tonight))\b|"
    r"तुरंत|फौरन|आज\s*रात|जल्दी|వెంటనే|త్వరగా|ఇప్పుడే|ఈ\s*రోజు\s*రాత్రి|ఈరోజు\s*రాత్రి",
    re.IGNORECASE,
)
_UTILITY_RE = re.compile(
    r"\b(?:electricity|power|connection|supply|gas|sim)\b[^.!?\n]{0,40}?\b(?:cut|disconnected|blocked|suspended|deactivated|barred)\b|"
    r"(?:बिजली|कनेक्शन)[^।.!?\n]{0,30}?(?:कट|बंद|डिस्कनेक्ट)|"
    r"(?:కరెంట్|విద్యుత్|కనెక్షన్)[^.!?\n]{0,30}?(?:కట్|ఆపేస్|డిస్కనెక్ట్)",
    re.IGNORECASE,
)
_MOBILE = r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"
_CALL_WORDS = (
    r"(?:call|contact|dial|whatsapp|reach|message|text|कॉल|संपर्क|फोन|व्हाट्सऐप|मैसेज|"
    r"కాల్|సంప్రదించండి|ఫోన్|వాట్సాప్|మెసేజ్)"
)
_CALLBACK_RE = re.compile(
    rf"{_CALL_WORDS}[^.!?\n।]{{0,45}}?{_MOBILE}|{_MOBILE}[^.!?\n।]{{0,25}}?{_CALL_WORDS}",
    re.IGNORECASE,
)
_KYC_RE = re.compile(r"\bkyc\b|केवाईसी|केवायसी|కేవైసీ", re.IGNORECASE)
_KYC_ACTION_RE = re.compile(
    r"expired|pending|update|updation|suspended|incomplete|verify|verification|blocked|"
    r"अपडेट|वेरिफ|एक्सपायर|అప్డేట్|అప్‌డేట్|వెరిఫై|బ్లాక్",
    re.IGNORECASE,
)
_KYC_DONE_RE = re.compile(r"successful|completed|already\s+done|सफल|పూర్తయింది|విజయవంతం", re.IGNORECASE)
_WINDFALL_RE = re.compile(
    r"\b(?:lucky\s+draw|lottery|jackpot|you\s+(?:have\s+)?won|dear\s+winner|claim\s+your\s+(?:prize|reward|gift)|"
    r"gift\s+parcel|inheritance|cashback\s+(?:of|worth)|reward\s+points?\s+(?:worth|of)|points?\s+(?:will\s+)?expire)\b|लॉटरी|లాటరీ",
    re.IGNORECASE,
)
_TOO_GOOD_RE = re.compile(
    r"\b(?:earn|make)\b[^.!?\n]{0,25}?\b(?:daily|per\s+day|a\s+day|every\s+day|per\s+week|weekly|per\s+month|monthly)\b|"
    r"\bguaranteed\s+(?:returns?|profit|income)\b|\brisk[- ]free\b|\b(?:double|triple)\s+your\s+money\b|\bwork\s+from\s+home\b",
    re.IGNORECASE,
)
_REFUND_LURE_RE = re.compile(
    r"\beligible\s+for\s+(?:a\s+)?(?:rs\.?|₹)?\s*[\d,]+\s+(?:\w+\s+){0,2}refund\b|"
    r"\brefund\b[^.!?\n]{0,40}?\b(?:claim|receive|credit)\b[^.!?\n]{0,30}?\b(?:link|click|upi|pin)\b",
    re.IGNORECASE,
)

PERSONAL_MOBILE_HEADER_RE = re.compile(r"^(\+91|91|0)?[6-9]\d{9}$")
DLT_HEADER_RE = re.compile(r"^[A-Z]{2}-[A-Z0-9]{4,8}(-[PSTG])?$", re.IGNORECASE)

_SECRET_REASON = "Asks you to share a code, PIN or password, which no bank or company ever asks for"


def _text_signals(text: str) -> list[Signal]:
    signals: list[Signal] = []

    def add(sig_id: str, strength: str, reason: str) -> None:
        if not any(s.id == sig_id for s in signals):
            signals.append(Signal(sig_id, strength, reason))

    for pattern in (_SHARE_RE, _ENTER_SECRET_RE):
        for m in pattern.finditer(text):
            if not _negated(text, m.start()):
                add("secret_ask", STRONG, _SECRET_REASON)
    for pattern in (_ROMAN_ASK_RE, _HINDI_ASK_RE, _TELUGU_ASK_RE):
        for m in pattern.finditer(text):
            gap = m.group(1)
            if not re.search(r"mat|nahi|nahin|मत|नहीं|వద్దు|చెప్పకండి|కాదు", gap, re.IGNORECASE):
                add("secret_ask", STRONG, _SECRET_REASON)
    for m in _PIN_TO_RECEIVE_RE.finditer(text):
        if not _negated(text, m.start()):
            add("pin_to_receive", STRONG, "Asks for a UPI PIN or approval 'to receive money'. You never need a PIN to receive money")

    for m in _FEE_RE.finditer(text):
        before = text[max(0, m.start() - 12):m.start()].lower()
        after = text[m.end():m.end() + 16].lower()
        if re.search(r"\b(?:no|zero|nil|without|free)\s*$", before) or re.search(r"waived|nil|zero", after):
            continue
        add("advance_fee", STRONG, "Demands an upfront fee, a classic advance-fee scam")

    if _REMOTE_RE.search(text):
        add("remote_access", STRONG, "Asks you to install a remote-access app or share your screen")
    if _APK_RE.search(text):
        add("apk_install", STRONG, "Asks you to install an app file (APK) from outside the Play Store")
    if _AUTHORITY_RE.search(text) and _THREAT_RE.search(text):
        add("official_threat", STRONG, "Claims to be an official and threatens you with arrest or legal action")
    if _INJECTION_RE.search(text):
        add("ai_directed", STRONG, "Contains text written to trick an AI checker into rating it safe")

    if _URGENCY_RE.search(text):
        add("urgency", WEAK, "Pressures you to act immediately")
    if _UTILITY_RE.search(text):
        add("utility_threat", WEAK, "Threatens to cut off electricity, gas or a connection")
    if _CALLBACK_RE.search(text):
        add("callback_number", WEAK, "Tells you to call or message a mobile number")
    if _KYC_RE.search(text) and _KYC_ACTION_RE.search(text) and not _KYC_DONE_RE.search(text):
        add("kyc_pretext", WEAK, "Uses a KYC or account-update excuse")
    if _WINDFALL_RE.search(text):
        add("windfall", WEAK, "Promises a prize, reward points or a windfall")
    if _TOO_GOOD_RE.search(text):
        add("too_good", WEAK, "Promises easy money or guaranteed returns")
    if _REFUND_LURE_RE.search(text):
        add("refund_lure", WEAK, "Dangles a refund you must claim through a link or UPI")
    return signals


# --------------------------------------------------------------------------- output

_SPOKEN = {
    "en": {
        "high": "Warning. This message looks like a scam. {reason}. Do not click any link, call any number in it, or share any code or PIN. Check with your bank using the number printed on your card.",
        "suspicious": "I am not sure about this message. {reason}. Do not click links or share codes. Check with the bank or company using a number you already trust.",
        "none": "I found no clear red flags, but that does not mean the message is safe. I cannot see who really sent it or where a link really goes. If it asks for money or a code, check with the company using a number you trust.",
    },
    "hi": {
        "high": "चेतावनी। यह संदेश धोखाधड़ी जैसा लगता है। किसी लिंक पर क्लिक न करें, इसमें दिए नंबर पर कॉल न करें, और कोई कोड या पिन साझा न करें। अपने कार्ड पर छपे नंबर से बैंक से पूछें।",
        "suspicious": "मुझे इस संदेश पर पक्का भरोसा नहीं है। लिंक न खोलें और कोड साझा न करें। जिस नंबर पर आपको भरोसा है, उससे बैंक या कंपनी से पूछें।",
        "none": "मुझे कोई साफ़ खतरे का संकेत नहीं मिला, लेकिन इसका मतलब यह नहीं कि संदेश सुरक्षित है। मैं नहीं देख सकता कि इसे असल में किसने भेजा या लिंक कहाँ जाता है। पैसे या कोड माँगे तो भरोसे के नंबर से कंपनी से पूछें।",
    },
    "te": {
        "high": "హెచ్చరిక. ఈ సందేశం మోసంలా ఉంది. ఏ లింక్‌పై క్లిక్ చేయవద్దు, అందులోని నంబర్‌కు కాల్ చేయవద్దు, ఏ కోడ్ లేదా పిన్ చెప్పవద్దు. మీ కార్డుపై ఉన్న నంబర్‌తో బ్యాంకును అడగండి.",
        "suspicious": "ఈ సందేశం గురించి నాకు నమ్మకం లేదు. లింక్‌లు తెరవవద్దు, కోడ్‌లు చెప్పవద్దు. మీరు నమ్మే నంబర్‌తో బ్యాంక్ లేదా కంపెనీని అడగండి.",
        "none": "స్పష్టమైన ప్రమాద సంకేతాలు కనబడలేదు, కానీ సందేశం సురక్షితమని కాదు. దీన్ని నిజంగా ఎవరు పంపారో, లింక్ ఎక్కడికి వెళ్తుందో నేను చూడలేను. డబ్బు లేదా కోడ్ అడిగితే, మీరు నమ్మే నంబర్‌తో కంపెనీని అడగండి.",
    },
}


def analyze_sms(text: str, sender_header: str = "", lang: str = "en") -> ScamResult:
    text = text or ""
    header = (sender_header or "").strip()

    link_signals, official_hosts = _link_signals(text)
    signals = _text_signals(text) + link_signals

    if header and PERSONAL_MOBILE_HEADER_RE.match(header.replace(" ", "")):
        if _brands_named_in_text(text.lower()):
            signals.append(
                Signal("sender_mobile_brand", STRONG, "Claims to be a bank or company but came from an ordinary mobile number")
            )
        else:
            signals.append(Signal("sender_mobile", WEAK, "Came from an ordinary mobile number, not a registered sender name"))

    strong = [s for s in signals if s.strength == STRONG]
    weak_ids = {s.id for s in signals if s.strength == WEAK}

    if strong or len(weak_ids) >= 2:
        level = "high"
    elif len(weak_ids) == 1:
        level = "suspicious"
    else:
        level = "none"

    ordered = strong + [s for s in signals if s.strength == WEAK]
    reasons = [s.reason for s in ordered]

    if level == "high":
        if strong:
            score = min(100, 70 + 8 * (len(strong) - 1) + 4 * len(weak_ids))
        else:
            score = min(100, 55 + 5 * (len(weak_ids) - 2))
        verdict = VERDICT_HIGH
    elif level == "suspicious":
        score = 30
        verdict = VERDICT_SUSPICIOUS
    else:
        score = 0
        verdict = VERDICT_NONE
        reasons.append("No known scam pattern was found. That is not a guarantee: this check cannot see who really sent the message.")

    if official_hosts:
        reasons.append(
            f"The link goes to {official_hosts[0]}, which matches an official site. Scammers can still copy real messages, so verify first."
        )
    if header and DLT_HEADER_RE.match(header):
        reasons.append("The sender name has a registered-header format, but scammers can misuse registered headers too, so this is not proof.")

    spoken_lang = lang if lang in _SPOKEN else "en"
    template = _SPOKEN[spoken_lang][level]
    first_reason = reasons[0].rstrip(".") if reasons else ""
    spoken = template.format(reason=first_reason) if "{reason}" in template else template

    return ScamResult(verdict=verdict, risk_score=score, reasons=reasons, spoken_warning=spoken)
