import io
import os
import re
from datetime import timedelta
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

    unlocked_stream = io.BytesIO()
    try:
        with pikepdf.open(io.BytesIO(pdf_bytes), password=password) as pdf:
            pdf.save(unlocked_stream)
    except pikepdf.PasswordError:
        raise PdfValidationError("Incorrect PDF password. Please check the password and try again.", 401)
    except pikepdf.PdfError:
        raise PdfValidationError("Malformed or unreadable PDF file.", 400)
    except Exception:
        raise PdfValidationError("Unable to open PDF file.", 400)

    unlocked_stream.seek(0)
    extracted_pages: list[str] = []
    try:
        with pdfplumber.open(unlocked_stream) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if text.strip():
                    extracted_pages.append(text)
    except Exception:
        raise PdfValidationError("Failed to read text from unlocked PDF.", 400)
    finally:
        unlocked_stream.close()

    full_text = "\n".join(extracted_pages).strip()
    if len(full_text) < 30:
        raise PdfValidationError(
            "Scanned or image-only PDF detected (no selectable text). SpeakOut cannot parse image-only statements without OCR.",
            422,
        )

    biller_match = re.search(r"Biller\s*:\s*(.+)", full_text, re.IGNORECASE)
    card_match = re.search(r"Card\s+Ending\s*:\s*(\d{4})", full_text, re.IGNORECASE)
    period_match = re.search(r"Statement\s+Period\s*:\s*([A-Za-z]+\s+\d{4})", full_text, re.IGNORECASE)
    total_match = re.search(r"Total\s+Amount\s+Due\s*:\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)", full_text, re.IGNORECASE)
    min_match = re.search(r"Minimum\s+Amount\s+Due\s*:\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)", full_text, re.IGNORECASE)
    due_match = re.search(r"Payment\s+Due\s+Date\s*:\s*(\d{4}-\d{2}-\d{2})", full_text, re.IGNORECASE)

    if not (biller_match and period_match and total_match and due_match):
        raise PdfValidationError(
            "Unsupported statement layout. Supported format requires Biller, Statement Period, Total Amount Due, and Payment Due Date.",
            422,
        )

    biller_name = biller_match.group(1).strip()
    biller_key = biller_name.lower().split()[0]
    account_last4 = card_match.group(1) if card_match else "0000"
    period_label = period_match.group(1).strip()
    total_due = _parse_int_amount(total_match.group(1))
    min_due = _parse_int_amount(min_match.group(1)) if min_match else total_due
    due_date = due_match.group(1).strip()

    parsed_emis: list[dict[str, Any]] = []
    transactions: list[dict[str, Any]] = []
    emi_tenure_available = False

    emi_with_tenure_re = re.compile(
        r"(\d{4}-\d{2}-\d{2})\s*\|\s*(.+?)\s*EMI\s*\((\d+)\s+of\s+(\d+)\)\s*\|\s*(?:Rs\.?|INR|₹)?\s*([\d,]+)",
        re.IGNORECASE,
    )
    emi_no_tenure_re = re.compile(
        r"(\d{4}-\d{2}-\d{2})\s*\|\s*(.+?)\s*EMI\s*\|\s*(?:Rs\.?|INR|₹)?\s*([\d,]+)",
        re.IGNORECASE,
    )
    generic_txn_re = re.compile(
        r"(\d{4}-\d{2}-\d{2})\s*\|\s*(.+?)\s*\|\s*(?:Rs\.?|INR|₹)?\s*([\d,]+)",
        re.IGNORECASE,
    )

    for line in full_text.splitlines():
        line = line.strip()
        m_tenure = emi_with_tenure_re.search(line)
        if m_tenure:
            paid = int(m_tenure.group(3))
            total_m = int(m_tenure.group(4))
            amt = _parse_int_amount(m_tenure.group(5))
            merchant = m_tenure.group(2).strip()
            emi_tenure_available = True
            parsed_emis.append(
                {
                    "merchant_name": merchant,
                    "monthly_amount": amt,
                    "paid_months": paid,
                    "total_months": total_m,
                    "remaining_months": max(0, total_m - paid),
                }
            )
            transactions.append(
                {
                    "date": m_tenure.group(1),
                    "description": f"{merchant} EMI ({paid} of {total_m})",
                    "amount": amt,
                }
            )
            continue

        m_no_tenure = emi_no_tenure_re.search(line)
        if m_no_tenure:
            amt = _parse_int_amount(m_no_tenure.group(3))
            merchant = m_no_tenure.group(2).strip()
            parsed_emis.append(
                {
                    "merchant_name": merchant,
                    "monthly_amount": amt,
                    "paid_months": None,
                    "total_months": None,
                    "remaining_months": None,
                }
            )
            transactions.append(
                {
                    "date": m_no_tenure.group(1),
                    "description": f"{merchant} EMI",
                    "amount": amt,
                }
            )
            continue

        m_txn = generic_txn_re.search(line)
        if m_txn:
            transactions.append(
                {
                    "date": m_txn.group(1),
                    "description": m_txn.group(2).strip(),
                    "amount": _parse_int_amount(m_txn.group(3)),
                }
            )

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
        "retention_policy": "Zero file retention: PDF was unlocked and parsed in memory only; password was never logged or stored.",
    }


def generate_large_print_pdf(statement: dict[str, Any]) -> bytes:
    reg_font, bold_font = _register_unicode_fonts()
    rupee = "₹" if reg_font == "SpeakOutSans" else "Rs."

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )

    title_style = ParagraphStyle(
        "LargeTitle",
        fontName=bold_font,
        fontSize=24,
        leading=30,
        textColor=colors.black,
    )
    body_style = ParagraphStyle(
        "LargeBody",
        fontName=reg_font,
        fontSize=20,
        leading=26,
        textColor=colors.black,
    )
    cell_style = ParagraphStyle(
        "LargeCell",
        fontName=reg_font,
        fontSize=16,
        leading=20,
        textColor=colors.black,
    )
    header_cell_style = ParagraphStyle(
        "LargeHeaderCell",
        fontName=bold_font,
        fontSize=16,
        leading=20,
        textColor=colors.white,
    )

    elements: list[Any] = [
        Paragraph(f"SpeakOut! Large-Print Statement", title_style),
        Spacer(1, 6 * mm),
        Paragraph(f"Biller: {statement['biller_name']} (Ending {statement['account_last4']})", body_style),
        Paragraph(f"Period: {statement['period_label']}", body_style),
        Paragraph(f"Total Due: {rupee}{statement['total_due']:,} | Min Due: {rupee}{statement['min_due']:,}", body_style),
        Paragraph(f"Due Date: {statement['due_date']}", body_style),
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
                Paragraph(str(txn.get("date", "")), cell_style),
                Paragraph(str(txn.get("description", "")), cell_style),
                Paragraph(f"{rupee}{int(txn.get('amount', 0)):,}", cell_style),
            ]
        )

    table = Table(table_data, colWidths=[34 * mm, 106 * mm, 36 * mm], repeatRows=1)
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