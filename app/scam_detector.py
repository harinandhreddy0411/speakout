import re
from dataclasses import dataclass

SHORT_URL_RE = re.compile(
    r"(https?://)?(bit\.ly|tinyurl\.com|t\.co|rb\.gy|shorturl\.at|cutt\.ly|is\.gd)/\S+",
    re.IGNORECASE,
)
RAW_IP_URL_RE = re.compile(r"https?://\d{1,3}(?:\.\d{1,3}){3}\S*", re.IGNORECASE)
PERSONAL_MOBILE_HEADER_RE = re.compile(r"^(\+91|91|0)?[6-9]\d{9}$")
DLT_HEADER_RE = re.compile(r"^[A-Z]{2}-[A-Z0-9]{4,8}(-[PSTG])?$", re.IGNORECASE)

SCAM_PHRASES: list[tuple[str, int, str]] = [
    ("electricity will be disconnected", 40, "Threatens immediate power disconnection"),
    ("power will be disconnected", 40, "Threatens immediate power disconnection"),
    ("connection will be cut tonight", 40, "Threatens immediate utility cut"),
    ("approve to receive", 45, "Asks you to approve a request to receive money (common fraud lure)"),
    ("enter upi pin to receive", 50, "Asks for UPI PIN to receive money (you never need a PIN to receive money)"),
    ("share otp", 50, "Asks you to share an OTP"),
    ("kyc blocked", 30, "Uses fake KYC suspension urgency"),
    ("update kyc immediately", 30, "Uses fake KYC suspension urgency"),
    ("pay rs 12", 35, "Requests a tiny token fee to trap you into a phishing link"),
    ("pay ₹12", 35, "Requests a tiny token fee to trap you into a phishing link"),
    ("call our officer", 25, "Directs you to call an unverified personal officer number"),
]

GENUINE_BANK_DOMAINS = (
    "hdfcbank.com",
    "hdfcbk.io",
    "sbi.co.in",
    "sbicard.com",
    "icicibank.com",
    "axisbank.com",
    "bescom.co.in",
)


@dataclass
class ScamResult:
    verdict: str
    risk_score: int
    reasons: list[str]
    spoken_warning: str


def analyze_sms(text: str, sender_header: str = "") -> ScamResult:
    cleaned = text.strip()
    lower = cleaned.lower()
    header = sender_header.strip()

    score = 0
    reasons: list[str] = []

    if SHORT_URL_RE.search(cleaned):
        score += 35
        reasons.append("Contains a shortened link that hides the real website")

    if RAW_IP_URL_RE.search(cleaned):
        score += 45
        reasons.append("Contains a raw IP address link instead of an official bank domain")

    for phrase, weight, explanation in SCAM_PHRASES:
        if phrase in lower:
            score += weight
            reasons.append(explanation)

    if header:
        if PERSONAL_MOBILE_HEADER_RE.match(header):
            score += 30
            reasons.append("Sent from a regular 10-digit mobile number rather than an official sender ID")
        elif DLT_HEADER_RE.match(header):
            if score > 0:
                reasons.append(
                    f"Sender header '{header}' matches DLT format, but registered headers can still be spoofed or abused"
                )

    has_genuine_domain = any(dom in lower for dom in GENUINE_BANK_DOMAINS)
    looks_like_standard_bill = (
        ("total due" in lower or "min due" in lower or "minimum due" in lower or "statement" in lower)
        and ("due date" in lower or "due on" in lower)
        and not SHORT_URL_RE.search(cleaned)
        and not RAW_IP_URL_RE.search(cleaned)
    )
    if (has_genuine_domain or looks_like_standard_bill) and score < 30:
        score = max(0, score - 15)

    score = min(100, score)

    if score >= 50:
        verdict = "HIGH RISK — LIKELY SCAM"
        spoken = (
            f"Warning: high risk, this looks like a scam. {reasons[0]}. "
            f"Do not click any link, do not share OTP, and do not enter your UPI PIN."
        )
    elif score >= 25:
        verdict = "SUSPICIOUS — VERIFY FIRST"
        spoken = (
            f"Caution: this message looks suspicious. {reasons[0]}. "
            f"Please verify directly with your bank or ask a family member before acting."
        )
    else:
        verdict = "NO RED FLAGS FOUND — STILL VERIFY WITH BANK"
        if not reasons:
            reasons.append("No common scam link, OTP trap, or disconnection threat was detected")
        spoken = (
            "No common scam red flags were found in this message, "
            "but never click unknown links and always verify payment amounts directly."
        )

    return ScamResult(
        verdict=verdict,
        risk_score=score,
        reasons=reasons,
        spoken_warning=spoken,
    )