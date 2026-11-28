import io
import os
import re
from datetime import date, timedelta
from xml.sax.saxutils import escape as xml_escape
from typing import Any

import pdfplumber
import pikepdf
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.db import LedgerRepository, ist_today

MAX_PDF_BYTES = 10 * 1024 * 1024

FONT_SEARCH_PATHS = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/DejaVuSans.ttf", "C:/Windows/Fonts/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
]

_FONTS_REGISTERED = False
_REGULAR_FONT = "Helvetica"
_BOLD_FONT = "Helvetica-Bold"


class PdfValidationError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _register_unicode_fonts() -> tuple[str, str]:
    global _FONTS_REGISTERED, _REGULAR_FONT, _BOLD_FONT
    if _FONTS_REGISTERED:
        return _REGULAR_FONT, _BOLD_FONT

    for reg_path, bold_path in FONT_SEARCH_PATHS:
        if os.path.exists(reg_path) and os.path.exists(bold_path):
            pdfmetrics.registerFont(TTFont("SpeakOutSans", reg_path))
            pdfmetrics.registerFont(TTFont("SpeakOutSans-Bold", bold_path))
            _REGULAR_FONT = "SpeakOutSans"
            _BOLD_FONT = "SpeakOutSans-Bold"
            break

    _FONTS_REGISTERED = True
    return _REGULAR_FONT, _BOLD_FONT


def _parse_int_amount(raw: str) -> int:
    digits = re.sub(r"[^\d.]", "", raw)
    return int(round(float(digits)))


_AMT = r"(?:Rs\.?|INR|₹)?[ \t]*([\d,]+(?:\.\d{1,2})?)"
_MON = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*"
_DATE = (
    rf"(\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}[/-]\d{{1,2}}[/-]\d{{4}}|\d{{1,2}}[ -]{_MON}[ ,-]+\d{{4}})"
)
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}

TOTAL_RE = re.compile(
    r"(?:Total\s+(?:Amount\s+)?Dues?|Total\s+Payment\s+Due|Total\s+Amount\s+Due|Total\s+Outstanding|Amount\s+Payable)[ \t]*[:\-]?[ \t]*" + _AMT,
    re.IGNORECASE,
)
MIN_RE = re.compile(r"Min(?:imum)?\s+(?:Amount\s+)?Due[ \t]*[:\-]?[ \t]*" + _AMT, re.IGNORECASE)
DUE_RE = re.compile(r"(?:Payment\s+)?Due\s+Date[ \t]*[:\-]?[ \t]*" + _DATE, re.IGNORECASE)
STATEMENT_DATE_RE = re.compile(r"Statement\s+Date[ \t]*[:\-]?[ \t]*" + _DATE, re.IGNORECASE)
PERIOD_MONTH_RE = re.compile(r"Statement\s+Period[ \t]*[:\-]?[ \t]*([A-Za-z]+\s+\d{4})", re.IGNORECASE)
PERIOD_RANGE_RE = re.compile(
    r"Statement\s+Period[ \t]*[:\-]?[ \t]*" + _DATE + r"\s*(?:to|-|–)\s*" + _DATE, re.IGNORECASE
)
CARD_RE = re.compile(
    r"(?:Card\s*(?:No\.?|Number|Ending)|Credit\s+Card\s+No\.?)\s*[:\-]?\s*([Xx*\d \-]{4,28})", re.IGNORECASE
)
TXN_RE = re.compile(
    rf"^{_DATE}\s*\|?\s*(.+?)\s*\|?\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{{1,2}})?)\s*(Dr|Cr)?\.?\s*$",
    re.IGNORECASE,
)
TENURE_RE = re.compile(r"\(?\b(\d{1,3})\s*(?:of|/)\s*(\d{1,3})\b\)?", re.IGNORECASE)
BILLER_LABEL_RE = re.compile(r"^\s*Biller\s*:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)

# bank name as printed on a statement -> (display name, stable key)
KNOWN_BANKS: list[tuple[str, str, str]] = [
    ("hdfc bank", "HDFC Bank", "hdfc"),
    ("icici bank", "ICICI Bank", "icici"),
    ("sbi card", "SBI Card", "sbi"),
    ("state bank of india", "State Bank of India", "sbi"),
    ("axis bank", "Axis Bank", "axis"),
    ("kotak", "Kotak Mahindra Bank", "kotak"),
    ("bank of baroda", "Bank of Baroda", "bob"),
    ("punjab national bank", "Punjab National Bank", "pnb"),
    ("indusind", "IndusInd Bank", "indusind"),
    ("yes bank", "YES Bank", "yes"),
    ("idfc first", "IDFC FIRST Bank", "idfc"),
    ("rbl bank", "RBL Bank", "rbl"),
    ("federal bank", "Federal Bank", "federal"),
    ("american express", "American Express", "amex"),
    ("standard chartered", "Standard Chartered", "sc"),
    ("hsbc", "HSBC", "hsbc"),
]


def _to_iso(raw: str) -> str | None:
    """Indian statements write dates day-first.  Returns None if not a real date."""

    raw = raw.strip().replace(",", " ")
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            return date.fromisoformat(raw).isoformat()
        m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", raw)
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        m = re.fullmatch(rf"(\d{{1,2}})[ -]({_MON})[ -]+(\d{{4}})", raw, re.IGNORECASE)
        if m:
            return date(int(m.group(3)), _MONTHS[m.group(2)[:3].lower()], int(m.group(1))).isoformat()
    except ValueError:
        return None
    return None


def _unlock(pdf_bytes: bytes, password: str) -> io.BytesIO:
    # Banks print the password in mixed conventions (upper case name, lower case
    # name...).  Trying the typed value plus its upper/lower case form is a
    # convenience for the one password the user typed, not guessing.
    candidates = [password]
    for variant in (password.upper(), password.lower()):
        if variant not in candidates:
            candidates.append(variant)

    wrong_password = False
    for candidate in candidates:
        out = io.BytesIO()
        try:
            with pikepdf.open(io.BytesIO(pdf_bytes), password=candidate) as pdf:
                pdf.save(out)
            out.seek(0)
            return out
        except pikepdf.PasswordError:
            wrong_password = True
            continue
        except pikepdf.PdfError:
            raise PdfValidationError("Malformed or unreadable PDF file.", 400)
        except Exception:
            raise PdfValidationError("Unable to open PDF file.", 400)
    if wrong_password:
        raise PdfValidationError("Incorrect PDF password. Please check the password and try again.", 401)
    raise PdfValidationError("Unable to open PDF file.", 400)


def _extract_text(stream: io.BytesIO) -> str:
    pages: list[str] = []
    try:
        with pdfplumber.open(stream) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if text.strip():
                    pages.append(text)
    except Exception:
        raise PdfValidationError("Failed to read text from unlocked PDF.", 400)
    finally:
        stream.close()
    return "\n".join(pages).strip()


def _header_row_fields(text: str) -> dict[str, Any]:
    """Statements that print labels in one row and values in the row below:

        Payment Due Date   Total Dues   Minimum Amount Due
        02/12/2026         14,820.00    1,480.00
    """

    lines = [ln.strip() for ln in text.splitlines()]
    for i, line in enumerate(lines[:-1]):
        labels: list[tuple[int, str]] = []
        for kind, pattern in (
            ("due", r"(?:Payment\s+)?Due\s+Date"),
            ("total", r"Total\s+(?:Amount\s+)?Dues?|Total\s+Amount\s+Due"),
            ("min", r"Min(?:imum)?\s+(?:Amount\s+)?Due"),
        ):
            m = re.search(pattern, line, re.IGNORECASE)
            if m:
                labels.append((m.start(), kind))
        if len(labels) < 2:
            continue
        values_line = next((ln for ln in lines[i + 1:i + 3] if ln), "")
        tokens: list[tuple[str, str]] = []
        for m in re.finditer(_DATE + r"|(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)", values_line, re.IGNORECASE):
            if m.group(1):
                tokens.append(("date", m.group(1)))
            elif m.group(2):
                tokens.append(("amount", m.group(2)))
        found: dict[str, Any] = {}
        for _, kind in sorted(labels):
            want = "date" if kind == "due" else "amount"
            for idx, (tok_kind, value) in enumerate(tokens):
                if tok_kind == want:
                    found[kind] = value
                    tokens.pop(idx)
                    break
        if found:
            return found
    return {}


def _detect_biller(text: str) -> tuple[str, str] | None:
    label = BILLER_LABEL_RE.search(text)
    if label:
        name = label.group(1).strip()
        return name, re.sub(r"[^a-z0-9]", "", name.lower().split()[0]) or "bank"
    head = text[:2500].lower()
    for needle, display, key in KNOWN_BANKS:
        if needle in head:
            suffix = " Credit Card" if "credit card" in head else ""
            return f"{display}{suffix}", key
    return None


def _parse_transactions(text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    transactions: list[dict[str, Any]] = []
    emis: list[dict[str, Any]] = []
    tenure_available = False

    for raw_line in text.splitlines():
        m = TXN_RE.match(raw_line.strip())
        if not m:
            continue
        iso = _to_iso(m.group(1))
        desc = m.group(2).strip(" |")
        if not iso or not re.search(r"[A-Za-z]", desc):
            continue
        amount = _parse_int_amount(m.group(3))
        is_credit = (m.group(4) or "").lower() == "cr"

        if re.search(r"\bEMI\b", desc, re.IGNORECASE) and not is_credit:
            tenure = TENURE_RE.search(desc)
            merchant = TENURE_RE.sub("", desc)
            merchant = re.sub(r"\bEMI\b|[-:()]+", " ", merchant, flags=re.IGNORECASE)
            merchant = re.sub(r"\s+", " ", merchant).strip() or desc
            paid = total = None
            if tenure:
                p, t = int(tenure.group(1)), int(tenure.group(2))
                if 1 <= p <= t <= 120:
                    paid, total = p, t
            if paid is not None:
                tenure_available = True
                emis.append(
                    {
                        "merchant_name": merchant,
                        "monthly_amount": amount,
                        "paid_months": paid,
                        "total_months": total,
                        "remaining_months": max(0, total - paid),
                    }
                )
                label = f"{merchant} EMI ({paid} of {total})"
            else:
                emis.append(
                    {
                        "merchant_name": merchant,
                        "monthly_amount": amount,
                        "paid_months": None,
                        "total_months": None,
                        "remaining_months": None,
                    }
                )
                label = f"{merchant} EMI"
            transactions.append({"date": iso, "description": label, "amount": amount})
        else:
            transactions.append(
                {"date": iso, "description": desc + (" (credit)" if is_credit else ""), "amount": amount}
            )
    return transactions, emis, tenure_available


def parse_uploaded_statement(
    pdf_bytes: bytes,
    password: str,
    repo: LedgerRepository,
    is_sample: bool = False,
) -> dict[str, Any]:
    if not pdf_bytes:
        raise PdfValidationError("Uploaded PDF file is empty.", 400)
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise PdfValidationError("PDF exceeds the 10 MB safety limit.", 413)

    full_text = _extract_text(_unlock(pdf_bytes, password))
    if len(full_text) < 30:
        raise PdfValidationError(
            "Scanned or image-only PDF detected (no selectable text). SpeakOut cannot parse image-only statements without OCR.",
            422,
        )

    layout = "labelled-fields"
    total_match = TOTAL_RE.search(full_text)
    min_match = MIN_RE.search(full_text)
    total_raw = total_match.group(1) if total_match else None
    min_raw = min_match.group(1) if min_match else None
    due_match = DUE_RE.search(full_text)
    due_raw = due_match.group(1) if due_match else None

    if not (total_raw and due_raw):
        header_fields = _header_row_fields(full_text)
        if header_fields:
            layout = "header-row"
            total_raw = total_raw or header_fields.get("total")
            min_raw = min_raw or header_fields.get("min")
            due_raw = due_raw or header_fields.get("due")

    biller = _detect_biller(full_text)
    due_date = _to_iso(due_raw) if due_raw else None

    missing = []
    if not biller:
        missing.append("bank name")
    if not total_raw:
        missing.append("total amount due")
    if not due_date:
        missing.append("payment due date")
    if missing:
        raise PdfValidationError(
            "Unsupported statement layout: could not find the " + ", ".join(missing) + ". "
            "SpeakOut reads statements that print these as labelled lines (for example 'Total Amount Due: Rs.14,820' "
            "and 'Payment Due Date: 02/12/2026') or as a label row with values underneath. "
            "Other bank layouts need a dedicated reader.",
            422,
        )

    biller_name, biller_key = biller  # type: ignore[misc]
    total_due = _parse_int_amount(total_raw)
    min_due = _parse_int_amount(min_raw) if min_raw else total_due

    card_match = CARD_RE.search(full_text)
    last4 = re.search(r"(\d{4})\s*$", card_match.group(1).strip()) if card_match else None
    account_last4 = last4.group(1) if last4 else "XXXX"

    period_label = None
    pm = PERIOD_MONTH_RE.search(full_text)
    if pm:
        period_label = pm.group(1).strip()
    else:
        rng = PERIOD_RANGE_RE.search(full_text)
        sd = STATEMENT_DATE_RE.search(full_text)
        anchor = _to_iso(rng.group(2)) if rng else (_to_iso(sd.group(1)) if sd else None)
        if anchor:
            period_label = date.fromisoformat(anchor).strftime("%B %Y")
    if not period_label:
        period_label = "Due " + date.fromisoformat(due_date).strftime("%B %Y")

    transactions, parsed_emis, emi_tenure_available = _parse_transactions(full_text)

    saved = repo.upsert_parsed_statement(
        biller_name=biller_name,
        biller_key=biller_key,
        account_last4=account_last4,
        period_label=period_label,
        total_due=total_due,
        min_due=min_due,
        due_date=due_date,
        parsed_emis=parsed_emis,
        transactions=transactions,
        emi_tenure_available=emi_tenure_available,
        is_sample=is_sample,
    )

    return {
        "statement_id": saved["statement_id"],
        "bill_id": saved["bill_id"],
        "biller_name": biller_name,
        "period_label": period_label,
        "total_due": total_due,
        "min_due": min_due,
        "due_date": due_date,
        "emis_found": len(parsed_emis),
        "emi_tenure_available": emi_tenure_available,
        "transactions_found": len(transactions),
        "layout": layout,
        "parse_note": (
            f"Read {len(transactions)} transactions. Compare the amounts with your paper statement "
            "before relying on them."
        ),
        "retention_policy": (
            "The PDF file and password are processed in memory and never written to disk or logged. "
            "The numbers read from it are kept only in your private session and deleted after "
            f"{int(os.getenv('SPEAKOUT_SESSION_TTL_MIN', '120'))} minutes of inactivity, or immediately "
            "if you tap Delete my data."
        ),
    }


def _fmt_short_date(iso: str) -> str:
    try:
        d = date.fromisoformat(iso)
        return f"{d.day} {d.strftime('%b')}"
    except (TypeError, ValueError):
        return str(iso)


def _fmt_long_date(iso: str) -> str:
    try:
        d = date.fromisoformat(iso)
        return f"{d.day} {d.strftime('%b %Y')}"
    except (TypeError, ValueError):
        return str(iso)


LARGE_PRINT_MIN_PT = 22


def generate_large_print_pdf(statement: dict[str, Any]) -> bytes:
    """Large-print statement.  Every character is at least 22pt."""

    reg_font, bold_font = _register_unicode_fonts()
    rupee = "₹" if reg_font == "SpeakOutSans" else "Rs."
    pt = LARGE_PRINT_MIN_PT

    def safe(value: Any) -> str:
        # ReportLab paragraphs parse <tags> and &entities; statement text is untrusted.
        return xml_escape(str(value))

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )

    title_style = ParagraphStyle("LargeTitle", fontName=bold_font, fontSize=pt + 6, leading=pt + 12, textColor=colors.black)
    body_style = ParagraphStyle("LargeBody", fontName=reg_font, fontSize=pt, leading=pt + 6, textColor=colors.black)
    cell_style = ParagraphStyle("LargeCell", fontName=reg_font, fontSize=pt, leading=pt + 5, textColor=colors.black)
    header_cell_style = ParagraphStyle("LargeHeaderCell", fontName=bold_font, fontSize=pt, leading=pt + 5, textColor=colors.white)

    elements: list[Any] = [
        Paragraph("SpeakOut! Large-Print Statement", title_style),
        Spacer(1, 6 * mm),
        Paragraph(f"Biller: {safe(statement['biller_name'])} (Ending {safe(statement['account_last4'])})", body_style),
        Paragraph(f"Period: {safe(statement['period_label'])}", body_style),
        Paragraph(f"Total Due: {rupee}{int(statement['total_due']):,}", body_style),
        Paragraph(f"Minimum Due: {rupee}{int(statement['min_due']):,}", body_style),
        Paragraph(f"Due Date: {safe(_fmt_long_date(statement['due_date']))}", body_style),
        Spacer(1, 8 * mm),
    ]

    table_data: list[list[Any]] = [
        [
            Paragraph("Date", header_cell_style),
            Paragraph("Description", header_cell_style),
            Paragraph("Amount", header_cell_style),
        ]
    ]
    for txn in statement.get("transactions", []):
        table_data.append(
            [
                Paragraph(safe(_fmt_short_date(txn.get("date", ""))), cell_style),
                Paragraph(safe(txn.get("description", "")), cell_style),
                Paragraph(f"{rupee}{int(txn.get('amount', 0)):,}", cell_style),
            ]
        )

    table = Table(table_data, colWidths=[34 * mm, 96 * mm, 48 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.black),
                ("GRID", (0, 0), (-1, -1), 1.0, colors.black),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.94, 0.94, 0.94)]),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)

    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


def generate_sample_locked_pdf(
    password: str = "HARI4821",
    total_due: int = 16240,
    include_emi_tenure: bool = True,
) -> bytes:
    today = ist_today()
    due = (today + timedelta(days=3)).isoformat()
    period = today.strftime("%B %Y")

    plain_buf = io.BytesIO()
    doc = SimpleDocTemplate(plain_buf, pagesize=A4)
    style = ParagraphStyle("SampleText", fontName="Helvetica", fontSize=11, leading=15)

    lines = [
        "Biller: HDFC Millennia Credit Card",
        "Card Ending: 4821",
        f"Statement Period: {period}",
        f"Total Amount Due: Rs.{total_due}",
        "Minimum Amount Due: Rs.1620",
        f"Payment Due Date: {due}",
        "Transactions:",
    ]
    if include_emi_tenure:
        lines.append(f"{(today - timedelta(days=10)).isoformat()} | Samsung 4K TV EMI (9 of 12) | Rs.3250")
        lines.append(f"{(today - timedelta(days=8)).isoformat()} | LG Double Door Fridge EMI (6 of 9) | Rs.3250")
    else:
        lines.append(f"{(today - timedelta(days=10)).isoformat()} | Samsung 4K TV EMI | Rs.3250")
    lines.append(f"{(today - timedelta(days=5)).isoformat()} | Apollo Pharmacy | Rs.2190")
    lines.append(f"{(today - timedelta(days=2)).isoformat()} | Ratnadeep Supermarket | Rs.7550")

    doc.build([Paragraph(line, style) for line in lines])
    plain_buf.seek(0)

    encrypted_buf = io.BytesIO()
    with pikepdf.open(plain_buf) as pdf:
        pdf.save(
            encrypted_buf,
            encryption=pikepdf.Encryption(owner=password, user=password, R=6),
        )
    return encrypted_buf.getvalue()