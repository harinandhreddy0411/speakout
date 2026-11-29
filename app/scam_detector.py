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
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from app.i18n import signal_label, t

STRONG = "strong"
WEAK = "weak"
MAX_TEXT_CHARS = 2000


@dataclass
class ScamResult:
    verdict: str
    verdict_key: str  # "red" | "cant"
    risk_score: int
    reasons: list[str]
    spoken_warning: str
    highlights: list[dict[str, object]] = field(default_factory=list)
    language_note: str | None = None
    code: str = ""


@dataclass(frozen=True)
class Signal:
    id: str
    strength: str
    start: int = 0
    end: int = 0
    text: str = ""


_ZERO_WIDTH = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")


def clean_text(text: str) -> str:
    """Normalise look-alike characters and strip invisible ones before any rule runs."""

    text = unicodedata.normalize("NFKC", text or "")
    text = _ZERO_WIDTH.sub("", text)
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()[:MAX_TEXT_CHARS]


_SECOND_LEVEL = {"co", "com", "org", "net", "gov", "ac", "edu", "nic", "bank"}


def registered_domain(host: str) -> str:
    """Approximate registrable domain (no public-suffix list): example.co.in -> example.co.in."""

    labels = host.lower().strip(".").split(".")
    if len(labels) <= 2:
        return ".".join(labels)
    if len(labels[-1]) == 2 and labels[-2] in _SECOND_LEVEL:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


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


def _extract_links(text: str) -> list[tuple[str, int, int]]:
    links: list[tuple[str, int, int]] = []
    for match in URL_RE.finditer(text):
        raw = match.group(0).rstrip(".,;:!?)'\"]")
        if raw and all(raw != existing[0] for existing in links):
            links.append((raw, match.start(), match.start() + len(raw)))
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

    for link, start, end in _extract_links(text):
        parts = urlsplit(link if "://" in link else "http://" + link)
        host = (parts.hostname or "").lower().rstrip(".")
        if not host:
            continue
        path_query = f"{parts.path}?{parts.query}".lower()

        def sig(sig_id: str, strength: str) -> Signal:
            return Signal(sig_id, strength, start, end, link)

        if "@" in parts.netloc:
            signals.append(sig("userinfo_link", STRONG))
            continue
        if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host):
            signals.append(sig("ip_link", STRONG))
            continue
        if "xn--" in host or any(ord(ch) > 127 for ch in host):
            signals.append(sig("punycode_link", STRONG))
            continue

        impersonated = [b for b in _brands_named_in_host(host) if not _is_official_for(host, b)]
        if impersonated:
            signals.append(sig("lookalike", STRONG))
            continue

        if _is_official_anywhere(host):
            official_hosts.append(host)
            continue

        if host in SHORTENERS:
            signals.append(sig("short_link", WEAK))
            continue

        if host.rsplit(".", 1)[-1] in SUSPICIOUS_TLDS:
            signals.append(sig("odd_tld", WEAK))
        if any(word in host or word in path_query for word in LINK_WORDS):
            signals.append(sig("link_login_words", WEAK))
        for brand in text_brands:
            if not _is_official_for(host, brand):
                signals.append(sig("brand_link_mismatch", WEAK))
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

DLT_HEADER_RE = re.compile(r"^[A-Z]{2}-[A-Z0-9]{4,8}(-[PSTG])?$", re.IGNORECASE)



_DOC_ASK_RE = re.compile(
    r"\b(?:send|share|whatsapp|upload|submit|forward)\b[^.!?\n]{0,35}?\b(?:aadhaar|aadhar|pan\s*card|passport|selfie|bank\s+statement|account\s+number|card\s+number|photo\s+id)\b",
    re.IGNORECASE,
)
_LOAN_LURE_RE = re.compile(
    r"\b(?:instant|pre[- ]?approved|easy)\s+loan\b|\bloan\b[^.!?\n]{0,40}?\b(?:approved|sanctioned)\b[^.!?\n]{0,40}?\b(?:no|without)\s+(?:documents?|cibil|credit\s+(?:check|score)|collateral)\b|"
    r"\b(?:no|without)\s+(?:documents?|cibil|credit\s+(?:check|score))\b",
    re.IGNORECASE,
)
_STOCK_TIPS_RE = re.compile(
    r"\bsure[- ]?shot\b|\b(?:stock|share|trading|ipo|crypto|options?)\s+tips?\b|\bjoin\b[^.!?\n]{0,25}?\b(?:whatsapp|telegram)\b[^.!?\n]{0,20}?\b(?:group|channel)\b|\bvip\s+(?:group|tips)\b",
    re.IGNORECASE,
)
_MONEY_URGENT_RE = re.compile(
    r"\b(?:urgent(?:ly)?|emergency)\b[^.!?\n]{0,60}?\b(?:send|transfer)\b[^.!?\n]{0,30}?(?:rs\.?|₹|\d{3,})|"
    r"\b(?:send|transfer)\b[^.!?\n]{0,30}?(?:rs\.?|₹)\s*\d[\d,]*[^.!?\n]{0,40}?\b(?:urgent(?:ly)?|emergency|will\s+(?:return|pay\s+back))\b|"
    r"\b(?:this\s+is\s+my\s+new\s+number|save\s+this\s+(?:new\s+)?number|changed\s+my\s+number|lost\s+my\s+phone)\b",
    re.IGNORECASE,
)
_PARCEL_FEE_RE = re.compile(
    r"\b(?:parcel|courier|package|shipment)\b[^.!?\n]{0,60}?\b(?:held|stuck|seized|customs|pending\s+delivery|returned)\b[^.!?\n]{0,60}?\b(?:pay|fee|charges?)\b|"
    r"\b(?:pay|fee|charges?)\b[^.!?\n]{0,40}?\b(?:release|clear(?:ance)?)\b[^.!?\n]{0,25}?\b(?:parcel|courier|package)\b",
    re.IGNORECASE,
)
_JOB_TASK_RE = re.compile(
    r"\b(?:like|subscribe|rate|review)\b[^.!?\n]{0,30}?\b(?:videos?|youtube|hotels?|products?|reels?)\b[^.!?\n]{0,40}?\b(?:earn|paid?|income|commission)\b",
    re.IGNORECASE,
)
_REFUSAL_NEAR = re.compile(r"వద్దు|मत|नहीं|कभी|\bmat\b|\bnahi\b|\bnahin\b|\bkabhi\b|never|do not|don't|dont|\bnot\b", re.IGNORECASE)


def _text_signals(text: str) -> list[Signal]:
    signals: list[Signal] = []
    seen: set[str] = set()

    def add(sig_id: str, strength: str, m: re.Match[str]) -> None:
        if sig_id in seen:
            return
        seen.add(sig_id)
        signals.append(Signal(sig_id, strength, m.start(), m.end(), m.group(0)))

    for pattern in (_SHARE_RE, _ENTER_SECRET_RE):
        for m in pattern.finditer(text):
            if not _negated(text, m.start()):
                add("secret_ask", STRONG, m)
    for pattern in (_ROMAN_ASK_RE, _HINDI_ASK_RE, _TELUGU_ASK_RE):
        for m in pattern.finditer(text):
            window = text[max(0, m.start() - 12): m.end() + 14]
            if not _REFUSAL_NEAR.search(window):
                add("secret_ask", STRONG, m)
    for m in _PIN_TO_RECEIVE_RE.finditer(text):
        if not _negated(text, m.start()):
            add("pin_to_receive", STRONG, m)
    for m in _DOC_ASK_RE.finditer(text):
        if not _negated(text, m.start()):
            add("doc_ask", STRONG, m)

    for m in _FEE_RE.finditer(text):
        before = text[max(0, m.start() - 12):m.start()].lower()
        after = text[m.end():m.end() + 16].lower()
        if re.search(r"\b(?:no|zero|nil|without|free)\s*$", before) or re.search(r"waived|nil|zero", after):
            continue
        add("advance_fee", STRONG, m)

    for sig_id, pattern in (("remote_access", _REMOTE_RE), ("apk_install", _APK_RE), ("ai_directed", _INJECTION_RE)):
        m = pattern.search(text)
        if m:
            add(sig_id, STRONG, m)
    authority, threat = _AUTHORITY_RE.search(text), _THREAT_RE.search(text)
    if authority and threat:
        add("official_threat", STRONG, authority)

    for sig_id, pattern in (
        ("urgency", _URGENCY_RE),
        ("utility_threat", _UTILITY_RE),
        ("callback_number", _CALLBACK_RE),
        ("windfall", _WINDFALL_RE),
        ("too_good", _TOO_GOOD_RE),
        ("refund_lure", _REFUND_LURE_RE),
        ("loan_lure", _LOAN_LURE_RE),
        ("stock_tips", _STOCK_TIPS_RE),
        ("money_urgent", _MONEY_URGENT_RE),
        ("parcel_fee", _PARCEL_FEE_RE),
        ("job_task", _JOB_TASK_RE),
    ):
        m = pattern.search(text)
        if m:
            add(sig_id, WEAK, m)
    kyc = _KYC_RE.search(text)
    if kyc and _KYC_ACTION_RE.search(text) and not _KYC_DONE_RE.search(text):
        add("kyc_pretext", WEAK, kyc)
    return signals


# --------------------------------------------------------------------------- output

# my signal id -> the id of its translated label in app.i18n.SIGNAL_LABELS
_LABEL_ID = {"secret_ask": "otp_ask", "advance_fee": "payment", "remote_access": "remote", "official_threat": "impersonation",
             "callback_number": "callback", "kyc_pretext": "pretext", "sender_mobile": "sender", "brand_link_mismatch": "link",
             "money_urgent": "money_urgent"}

_INDIC = re.compile(r"[\u0900-\u097F\u0C00-\u0C7F\u0B80-\u0BFF\u0C80-\u0CFF\u0980-\u09FF]")
_LETTER = re.compile(r"[^\W\d_]")
SENDER_MOBILE = re.compile(r"^\+?(?:91)?[\s-]?[6-9]\d{4}[\s-]?\d{5}$")
DLT_HEADER_RE = re.compile(r"^[A-Z]{2}-[A-Z0-9]{4,8}(-[PSTG])?$", re.IGNORECASE)


def _is_mostly_non_latin(text: str) -> bool:
    letters = _LETTER.findall(text)
    if not letters:
        return False
    return sum(1 for ch in letters if _INDIC.match(ch)) / len(letters) >= 0.3


def _excerpt(sig: Signal) -> str:
    text = re.sub(r"\s+", " ", sig.text).strip()
    return text if len(text) <= 60 else text[:57] + "..."


def analyze_sms(text: str, sender_header: str = "", lang: str = "en") -> ScamResult:
    lang = lang if lang in ("en", "hi", "te") else "en"
    cleaned = clean_text(text)

    link_signals, official_hosts = _link_signals(cleaned)
    signals = _text_signals(cleaned) + link_signals

    header = (sender_header or "").strip()
    if header and SENDER_MOBILE.match(header):
        brand = _brands_named_in_text(cleaned.lower())
        signals.append(Signal("sender_brand", STRONG, 0, 0, header) if brand else Signal("sender_mobile", WEAK, 0, 0, header))

    strong_ids = {s.id for s in signals if s.strength == STRONG}
    weak_ids = {s.id for s in signals if s.strength == WEAK}
    is_red = bool(strong_ids) or len(weak_ids) >= 2

    first: dict[str, Signal] = {}
    for s in sorted(signals, key=lambda s: (s.strength != STRONG, s.start)):
        first.setdefault(s.id, s)
    kinds = list(first)

    def label(sig_id: str) -> str:
        return signal_label(lang, _LABEL_ID.get(sig_id, sig_id))

    reasons = [f"{label(k)} — “{_excerpt(first[k])}”" if first[k].text else label(k) for k in kinds]

    if is_red:
        code = "red"
        key = "red"
        risk = min(100, 75 + 5 * max(0, len(kinds) - 1) + (5 if len(strong_ids) > 1 else 0))
        spoken = t_("scam_red", lang, reason="; ".join(label(k) for k in kinds[:2]))
        verdict = t_("verdict_red", lang)
    else:
        key = "cant"
        has_otp = bool(re.search(r"\botp\b|one[- ]time|ఓటీపీ|ओटीपी", cleaned, re.IGNORECASE))
        code = "weak_only" if weak_ids else ("otp" if has_otp else "none")
        risk = {"otp": 40, "weak_only": 35}.get(code, 30)
        reasons.append(t_({"otp": "scam_why_otp", "weak_only": "scam_why_weak_only"}.get(code, "scam_why_no_model"), lang))
        reason_text = "; ".join(label(k) for k in kinds[:2]) or t_("scam_no_reason", lang)
        spoken = t_("scam_cant", lang, reason=reason_text)
        verdict = t_("verdict_cant", lang)

    if official_hosts:
        reasons.append(f"{official_hosts[0]} matches an official website, but scammers can copy real messages: verify first.")

    note = t_("scam_non_english", lang) if _is_mostly_non_latin(cleaned) else None
    if note:
        reasons.append(note)
        if not is_red:
            spoken = f"{note} {spoken}"

    highlights = [
        {"id": s.id, "strength": s.strength, "start": s.start, "end": s.end, "text": s.text}
        for s in sorted(signals, key=lambda s: (s.start, s.id))
        if s.end > s.start
    ]
    return ScamResult(verdict=verdict, verdict_key=key, risk_score=risk, reasons=reasons, spoken_warning=spoken,
                      highlights=highlights, language_note=note, code=code)


def t_(key: str, lang: str, **fields: object) -> str:
    return t(lang, key, **fields)
