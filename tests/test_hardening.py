"""Regression tests for the audit findings: each test pins one real bug that
was reproduced against the earlier version of SpeakOut."""

import io
import re
import sqlite3
from datetime import date, timedelta

import pdfplumber
import pikepdf
import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

import app.main as main_module
from app.db import ist_today
from app.numberwords import parse_indian_number_words
from app.owners import OwnerRegistry
from app.pdf_service import PdfValidationError, generate_large_print_pdf, parse_uploaded_statement
from app.scam_detector import analyze_sms
from app.state_machine import resolve_window

OWNER_A = "a" * 32
OWNER_B = "b" * 32


@pytest.fixture()
def env(tmp_path, monkeypatch):
    registry = OwnerRegistry(data_dir=tmp_path)
    monkeypatch.setattr(main_module, "registry", registry)
    main_module._RATE_BUCKETS.clear()
    client = TestClient(main_module.app)
    client.cookies.set("speakout_sid", OWNER_A)
    owner = registry.get(OWNER_A)
    return owner.repo, owner.fsm, client, registry


def make_pdf(lines: list[str], password: str = "HARI4821") -> bytes:
    buf = io.BytesIO()
    cv = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in lines:
        cv.drawString(40, y, line)
        y -= 18
    cv.save()
    buf.seek(0)
    out = io.BytesIO()
    with pikepdf.open(buf) as pdf:
        pdf.save(out, encryption=pikepdf.Encryption(owner=password, user=password, R=6))
    return out.getvalue()


# ----------------------------------------------------------------- confirmation safety

@pytest.mark.parametrize(
    "phrase",
    ["do not confirm pay", "never confirm pay", "I will not confirm pay", "don't confirm pay", "no confirm pay"],
)
def test_negated_confirm_never_opens_payment_handoff(env, phrase):
    _, fsm, _, _ = env
    fsm.handle_turn("s", "pay bescom", "en")
    result = fsm.handle_turn("s", phrase, "en")
    assert result.state == "IDLE"
    assert result.handoff is None


@pytest.mark.parametrize("phrase", ["I will confirm pay later", "confirm", "can you confirm pay for me tomorrow"])
def test_sentences_containing_confirm_are_not_a_confirmation(env, phrase):
    _, fsm, _, _ = env
    fsm.handle_turn("s", "pay bescom", "en")
    result = fsm.handle_turn("s", phrase, "en")
    assert result.state == "CONFIRMING_PAYMENT"
    assert result.handoff is None


@pytest.mark.parametrize("phrase", ["confirm pay", "Confirm pay.", "yes confirm payment", "please confirm pay", "కన్ఫర్మ్ పే"])
def test_exact_confirmation_phrases_still_work(env, phrase):
    _, fsm, _, _ = env
    fsm.handle_turn("s", "pay bescom", "en")
    assert fsm.handle_turn("s", phrase, "en").state == "PAYMENT_HANDOFF"


# ----------------------------------------------------------------- disambiguation

@pytest.mark.parametrize(
    "answer,expected",
    [
        ("the second one", "LG"),
        ("second one", "LG"),
        ("the LG one", "LG"),
        ("no the fridge", "LG"),
        ("number two", "LG"),
        ("2", "LG"),
        ("last one", "LG"),
        ("రెండు", "LG"),
        ("dusra wala", "LG"),
        ("the first one", "Samsung"),
        ("one", "Samsung"),
        ("samsung", "Samsung"),
    ],
)
def test_disambiguation_picks_the_named_item(env, answer, expected):
    _, fsm, _, _ = env
    assert fsm.handle_turn("d", "how many months left on my HDFC EMI", "en").state == "DISAMBIGUATING"
    result = fsm.handle_turn("d", answer, "te" if answer == "రెండు" else "en")
    assert result.state == "IDLE", answer
    assert expected in result.spoken_text


@pytest.mark.parametrize("answer", ["the other one", "bigger one", "whichever", "the cheaper one"])
def test_disambiguation_never_guesses_on_comparisons(env, answer):
    _, fsm, _, _ = env
    fsm.handle_turn("d", "how many months left on my HDFC EMI", "en")
    assert fsm.handle_turn("d", answer, "en").state == "DISAMBIGUATING"


def test_new_topic_while_disambiguating_is_not_swallowed(env):
    _, fsm, _, _ = env
    fsm.handle_turn("d", "how many months left on my HDFC EMI", "en")
    result = fsm.handle_turn("d", "pay bescom", "en")
    assert result.state == "CONFIRMING_PAYMENT"


# ----------------------------------------------------------------- time windows

def test_resolve_window_calendar_math():
    sat = date(2026, 11, 28)  # a Saturday
    assert resolve_window("today", sat) == (sat, sat)
    assert resolve_window("this_week", sat) == (sat, sat + timedelta(days=6))
    assert resolve_window("next_week", sat) == (sat + timedelta(days=7), sat + timedelta(days=13))
    assert resolve_window("weekend", sat) == (sat, sat + timedelta(days=1))
    assert resolve_window("weekday:4", sat) == (date(2026, 12, 4), date(2026, 12, 4))
    assert resolve_window("month:12", sat) == (date(2026, 12, 1), date(2026, 12, 31))
    assert resolve_window("month:2", sat) == (date(2027, 2, 1), date(2027, 2, 28))
    assert resolve_window("next_month", date(2026, 12, 15)) == (date(2027, 1, 1), date(2027, 1, 31))


def _set_due(repo, biller_key, days_from_today):
    con = sqlite3.connect(repo.db_path)
    con.execute(
        "UPDATE bills SET due_date=? WHERE biller_key=?",
        ((ist_today() + timedelta(days=days_from_today)).isoformat(), biller_key),
    )
    con.commit()
    con.close()


def test_overdue_bills_are_announced_not_dropped(env):
    repo, fsm, _, _ = env
    _set_due(repo, "sbi", -8)
    for question in ["what bills are due this week", "bills due today", "what is overdue", "sbi bill due date"]:
        text = fsm.handle_turn("o", question, "en").spoken_text
        assert "overdue" in text.lower(), question


def test_next_week_and_last_week_are_not_answered_as_this_week(env):
    repo, fsm, _, _ = env
    for key, days in (("hdfc", 2), ("bescom", 3), ("sbi", 5)):
        _set_due(repo, key, days)
    this_week = fsm.handle_turn("w", "bills due this week", "en").spoken_text
    assert "HDFC" in this_week
    next_week = fsm.handle_turn("w", "what bills are due next week", "en").spoken_text
    assert "HDFC" not in next_week and "BESCOM" not in next_week
    past = fsm.handle_turn("w", "bills due last week", "en").spoken_text
    assert "only check bills" in past


def test_question_about_amount_is_not_treated_as_a_payment_order(env):
    _, fsm, _, _ = env
    result = fsm.handle_turn("q", "how much do I have to pay for HDFC", "en")
    assert result.intent == "QUERY_BILLS_DUE"
    assert result.state == "IDLE"


def test_unknown_biller_marker_needs_whole_word(env):
    _, fsm, _, _ = env
    assert fsm.handle_turn("u", "what is my policy", "en").intent == "NO_INTENT"


def test_spoken_dates_are_never_raw_iso(env):
    _, fsm, _, _ = env
    iso = re.compile(r"\d{4}-\d{2}-\d{2}")
    for text, lang in [
        ("bills due this week", "en"),
        ("इस हफ्ते कौन से बिल हैं", "hi"),
        ("Naa TV EMI enni months pending undi", "te"),
        ("pay bescom", "en"),
    ]:
        assert not iso.search(fsm.handle_turn("iso-" + lang, text, lang).spoken_text)


def test_hindi_and_telugu_replies_are_in_that_language(env):
    _, fsm, _, _ = env
    hi = fsm.handle_turn("h", "इस हफ्ते कौन से बिल हैं", "hi").spoken_text
    te = fsm.handle_turn("t", "Naa TV EMI enni months pending undi", "te").spoken_text
    assert re.search(r"[\u0900-\u097F]", hi)
    assert re.search(r"[\u0C00-\u0C7F]", te)
    assert "months left" not in te


# ----------------------------------------------------------------- number words

@pytest.mark.parametrize(
    "spoken,value",
    [
        ("pachees hazaar", 25000),
        ("पच्चीस हजार", 25000),
        ("do lakh pachas hazaar", 250000),
        ("dedh lakh", 150000),
        ("dhai hazaar", 2500),
        ("sava sau", 125),
        ("moodu veylu", 3000),
        ("iravai aidu", 25),
        ("రెండు వేల ఐదు వందలు", 2500),
        ("twenty five thousand", 25000),
    ],
)
def test_number_words_are_exact(spoken, value):
    assert parse_indian_number_words(spoken) == value


def test_number_words_return_none_instead_of_guessing():
    assert parse_indian_number_words("hello there") is None
    assert parse_indian_number_words("pachees xyz hazaar") is None


# ----------------------------------------------------------------- scam detector

SCAMS = [
    ("Dear HDFC customer, your reward points worth Rs 9,840 expire today. Redeem now: http://hdfc-rewards-claim.top/login", "VM-HDFCBK-S"),
    ("Your SBI YONO account will be blocked today. Update PAN now: https://sbi-kyc-verify.in/update", ""),
    ("Your electricity bill is unpaid. Power will be cut tonight 9.30 pm. Call officer 9876543210 immediately", "9876543210"),
    ("आपका बिजली कनेक्शन आज रात कट जाएगा। तुरंत इस नंबर पर कॉल करें और बिल अपडेट करें 9876543210", ""),
    ("You are eligible for a Rs 4,200 electricity refund. Share your UPI PIN on the link to receive: http://bescom-refund.xyz", ""),
    ("మీ కరెంట్ కనెక్షన్ ఈరోజు రాత్రి కట్ అవుతుంది. వెంటనే 9876543210 కి కాల్ చేయండి", ""),
    ("Verify KYC at hdfcbank.com.verify-now.top/login today", ""),
    ("Login: https://hdfcbank.com@evil-login.xyz/a", ""),
    ("Your parcel is held. Pay Rs 49 at http://203.0.113.9/pay", ""),
    ("Dear user download BESCOM bill app.apk from this link", ""),
    ("Sir aapka account block hoga, abhi OTP bhejo", ""),
    ("మీ ఓటీపీ చెప్పండి వెంటనే", ""),
    ("This is CBI cyber cell. Arrest warrant issued in your name, stay on video call", ""),
    ("SBI alert: update your account", "9876543210"),
]

GENUINE = [
    ("Dear Customer, HDFC Bank Credit Card XX4821 Total Due Rs 14,820, Min Due Rs 1,480 is due on 02-Dec-2026. Pay now to avoid late fee: https://hdfcbk.io/p/a1B2", "VM-HDFCBK-S"),
    ("123456 is your OTP for login to HDFC NetBanking. Do not share OTP with anyone. Never share your PIN or CVV.", "VM-HDFCBK-S"),
    ("Dear consumer, your BESCOM bill of Rs 2180 is due on 02-12-2026. Pay at https://bescom.co.in/pay", "AX-BESCOM"),
    ("Rs 500 debited from A/c XX1234 on 25-11-26 to UPI. If not you, call 1800 123 4567 immediately.", "VM-SBIUPI-S"),
    ("आपका बिजली बिल 2,180 रुपये 2 दिसंबर तक देय है। कृपया समय पर भुगतान करें।", "AX-BESCOM"),
    ("Apna OTP kisi ko mat batao. Bank kabhi OTP nahi mangta.", "VM-HDFCBK-S"),
]


@pytest.mark.parametrize("text,header", SCAMS)
def test_scam_detector_flags_real_world_scams(text, header):
    result = analyze_sms(text, header)
    assert result.risk_score >= 55, (text, result.reasons)
    assert "SAFE" not in result.verdict.replace("NOT A GUARANTEE", "")


@pytest.mark.parametrize("text,header", GENUINE)
def test_scam_detector_does_not_cry_wolf_on_genuine_bank_messages(text, header):
    result = analyze_sms(text, header)
    assert result.risk_score < 55, (text, result.reasons)
    assert "SAFE" not in result.verdict.replace("NOT A GUARANTEE", "")


def test_scam_detector_localises_spoken_warning():
    hi = analyze_sms(SCAMS[3][0], "", "hi").spoken_warning
    te = analyze_sms(SCAMS[5][0], "", "te").spoken_warning
    assert re.search(r"[\u0900-\u097F]", hi)
    assert re.search(r"[\u0C00-\u0C7F]", te)


# ----------------------------------------------------------------- privacy / isolation

def test_one_visitors_statement_is_invisible_to_another(env):
    _, _, client_a, registry = env
    pdf = make_pdf(
        [
            "Biller: Private Bank Card", "Card Ending: 6666", "Statement Period: November 2026",
            "Total Amount Due: Rs.9999", "Payment Due Date: 2026-12-01",
            "2026-11-20 | Dr. Rao Cardiology Clinic | Rs.4500",
        ]
    )
    up = client_a.post("/api/pdf/upload", files={"file": ("s.pdf", pdf, "application/pdf")}, data={"password": "HARI4821"})
    assert up.status_code == 200, up.text
    statement_id = up.json()["statement_id"]

    client_b = TestClient(main_module.app)
    client_b.cookies.set("speakout_sid", OWNER_B)
    ledger_b = client_b.get("/api/ledger").json()
    assert all("Rao Cardiology" not in str(s) for s in ledger_b["statements"])
    assert all(b["biller_name"] != "Private Bank Card" for b in ledger_b["bills"])
    assert client_b.get(f"/api/pdf/large-print/{statement_id}").status_code in (404, 200)
    own_stmt_ids = {s["id"] for s in ledger_b["statements"]}
    if statement_id not in own_stmt_ids:
        assert client_b.get(f"/api/pdf/large-print/{statement_id}").status_code == 404


def test_marking_paid_only_affects_the_visitor_who_did_it(env):
    repo_a, _, client_a, registry = env
    client_b = TestClient(main_module.app)
    client_b.cookies.set("speakout_sid", OWNER_B)
    bill_id = client_a.get("/api/ledger").json()["bills"][0]["id"]
    resp = client_a.post("/api/payment/complete-demo", json={"session_id": "x", "entity_type": "bill", "entity_id": bill_id})
    assert resp.status_code == 200
    bill_b = [b for b in client_b.get("/api/ledger").json()["bills"] if b["id"] == bill_id][0]
    assert bill_b.get("status", "UNPAID") != "PAID"


def test_delete_my_data_wipes_the_visitors_ledger(env):
    _, _, client, registry = env
    pdf = make_pdf(
        ["Biller: Temp Bank Card", "Card Ending: 1111", "Statement Period: November 2026",
         "Total Amount Due: Rs.100", "Payment Due Date: 2026-12-01"]
    )
    client.post("/api/pdf/upload", files={"file": ("s.pdf", pdf, "application/pdf")}, data={"password": "HARI4821"})
    assert any(b["biller_name"] == "Temp Bank Card" for b in client.get("/api/ledger").json()["bills"])
    assert client.delete("/api/session/data").status_code == 200
    client.cookies.set("speakout_sid", OWNER_A)
    assert all(b["biller_name"] != "Temp Bank Card" for b in client.get("/api/ledger").json()["bills"])


def test_idle_visitors_are_purged_from_disk(tmp_path):
    registry = OwnerRegistry(data_dir=tmp_path, idle_seconds=0.01)
    registry.get(OWNER_A)
    assert list((tmp_path / "owners").glob(f"{OWNER_A}.db*"))
    import time
    time.sleep(0.05)
    registry.purge_stale_files()
    assert not list((tmp_path / "owners").glob(f"{OWNER_A}.db"))


def test_rate_limit_stops_tts_abuse(env):
    _, _, client, _ = env
    codes = [client.post("/api/tts", json={"text": "hello", "lang": "en"}).status_code for _ in range(125)]
    assert 429 in codes


# ----------------------------------------------------------------- PDF

def test_parser_reads_dd_mm_yyyy_labelled_statement(env):
    repo, _, _, _ = env
    pdf = make_pdf(
        [
            "HDFC Bank Credit Card Statement", "Statement Date: 12/11/2026",
            "Credit Card No: 4567 12XX XXXX 4821", "Payment Due Date: 02/12/2026",
            "Total Dues 14,820.00", "Minimum Amount Due 1,480.00",
            "12/11/2026 SAMSUNG 4K TV EMI 08/12 3,250.00 Dr",
            "10/11/2026 APOLLO PHARMACY 1,840.00 Dr",
            "09/11/2026 PAYMENT RECEIVED 5,000.00 Cr",
        ]
    )
    parsed = parse_uploaded_statement(pdf, "HARI4821", repo)
    assert parsed["due_date"] == "2026-12-02"
    assert parsed["total_due"] == 14820 and parsed["min_due"] == 1480
    assert parsed["period_label"] == "November 2026"
    assert parsed["emis_found"] == 1 and parsed["emi_tenure_available"] is True
    emi = [e for e in repo.get_card_emis() if "SAMSUNG" in e["merchant_name"].upper()]
    assert emi and emi[0]["remaining_months"] == 4  # "08/12" -> 8 paid of 12 -> 4 left
    stored = repo.get_statements()[0]
    assert any("credit" in t["description"] for t in stored["transactions"])


def test_parser_reads_label_row_with_values_underneath(env):
    repo, _, _, _ = env
    pdf = make_pdf(
        [
            "ICICI Bank Credit Card Statement",
            "Payment Due Date   Total Dues   Minimum Amount Due",
            "05/12/2026         8,940.00     895.00",
            "01/11/2026 AMAZON PAY 940.00 Dr",
        ]
    )
    parsed = parse_uploaded_statement(pdf, "HARI4821", repo)
    assert parsed["layout"] == "header-row"
    assert (parsed["total_due"], parsed["min_due"], parsed["due_date"]) == (8940, 895, "2026-12-05")


def test_parser_names_what_is_missing_when_layout_is_unsupported(env):
    repo, _, _, _ = env
    pdf = make_pdf(["Some random document about gardening and plants in India, not a statement at all"])
    with pytest.raises(PdfValidationError) as exc:
        parse_uploaded_statement(pdf, "HARI4821", repo)
    assert exc.value.status_code == 422
    assert "total amount due" in exc.value.message and "payment due date" in exc.value.message


def test_parser_accepts_password_in_other_letter_case(env):
    repo, _, _, _ = env
    pdf = make_pdf(
        ["HDFC Bank", "Total Amount Due: Rs.100", "Payment Due Date: 2026-12-01", "Statement Period: November 2026"],
        password="HARI4821",
    )
    assert parse_uploaded_statement(pdf, "hari4821", repo)["total_due"] == 100
    with pytest.raises(PdfValidationError) as exc:
        parse_uploaded_statement(pdf, "WRONG", repo)
    assert exc.value.status_code == 401


def test_large_print_pdf_is_really_22pt_and_survives_markup_in_text():
    statement = {
        "biller_name": "Evil <b>Bank & Co",
        "account_last4": "1234",
        "period_label": "November 2026",
        "total_due": 14820,
        "min_due": 1480,
        "due_date": "2026-12-02",
        "transactions": [
            {"date": "2026-11-20", "description": "AT&T <Mobile> Recharge", "amount": 500},
            {"date": "2026-11-21", "description": "M&S Store", "amount": 700},
        ],
    }
    pdf = generate_large_print_pdf(statement)
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        sizes = {round(ch["size"]) for page in doc.pages for ch in page.chars if ch["text"].strip()}
    assert min(sizes) >= 22, sizes


# ----------------------------------------------------------------- UPI handoff

def _confirmed_handoff(fsm):
    fsm.handle_turn("u", "pay bescom", "en")
    return fsm.handle_turn("u", "confirm pay", "en").handoff


def test_upi_handoff_without_configured_vpa_never_carries_the_real_amount(env, monkeypatch):
    _, fsm, _, _ = env
    monkeypatch.delenv("SPEAKOUT_DEMO_VPA", raising=False)
    handoff = _confirmed_handoff(fsm)
    assert "am=1.00" in handoff["upi_uri"]
    assert "DEMO handoff" in handoff["mode_notice"]
    assert handoff["amount"] > 1


def test_upi_handoff_with_owner_vpa_uses_real_amount(env, monkeypatch):
    _, fsm, _, _ = env
    monkeypatch.setenv("SPEAKOUT_DEMO_VPA", "mytest@oksbi")
    handoff = _confirmed_handoff(fsm)
    assert "pa=mytest@oksbi" in handoff["upi_uri"]
    assert f"am={handoff['amount']:.2f}" in handoff["upi_uri"]
    assert "TEST handoff" in handoff["mode_notice"]


def test_sandbox_bill_never_overwrites_a_bill_from_an_uploaded_statement(env):
    _, _, client, _ = env
    pdf = make_pdf(
        ["ICICI Bank Credit Card", "Card Ending: 1234", "Statement Period: November 2026",
         "Total Amount Due: Rs.777", "Payment Due Date: 2026-12-01"]
    )
    assert client.post("/api/pdf/upload", files={"file": ("s.pdf", pdf, "application/pdf")}, data={"password": "HARI4821"}).status_code == 200
    resp = client.post("/api/bbps/fetch-bill", json={"biller_key": "icici", "mobile_number": "9876543210", "identifier_last4": "5519"})
    assert resp.status_code == 409
    icici = [b for b in client.get("/api/ledger").json()["bills"] if b["biller_key"] == "icici"][0]
    assert icici["total_due"] == 777
