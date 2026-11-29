"""HTTP-level tests (cookies, privacy between browsers, size and rate limits, localized replies)."""

import io

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.limits import SlidingWindowLimiter
from app.pdf_service import generate_sample_locked_pdf

BAD_DATE_PDF_LINES = [
    "Biller: Zeta Bank Card", "Card Ending: 1111", "Statement Period: November 2026",
    "Total Amount Due: Rs.5000", "Payment Due Date: 2026-13-45",
]


def make_pdf(lines):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    buf = io.BytesIO()
    style = ParagraphStyle("s", fontName="Helvetica", fontSize=11, leading=15)
    SimpleDocTemplate(buf, pagesize=A4).build([Paragraph(line, style) for line in lines])
    return buf.getvalue()


def turn(client, text, lang="en", sid="tab-1", alternatives=None):
    resp = client.post(
        "/api/voice/turn",
        json={"session_id": sid, "text": text, "lang": lang, "alternatives": alternatives or []},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def second_browser():
    other = TestClient(main_module.app)
    other.get("/health")
    return other


# --------------------------------------------------------------------------- basics
def test_health_reports_ist_and_zero_key_mode(api_env, monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    _, _, client = api_env
    data = client.get("/health").json()
    assert data["status"] == "ok"
    assert data["timezone"] == "Asia/Kolkata" and data["utc_offset"] == "+0530"
    assert data["supported_languages"] == ["en", "hi", "te"]
    assert data["sarvam_stt_enabled"] is False
    assert "is_sample_data" not in data  # health is not tied to one visitor's data


def test_first_response_sets_a_private_http_only_cookie(registry, monkeypatch):
    monkeypatch.setattr(main_module, "registry", registry)
    client = TestClient(main_module.app)
    resp = client.get("/")
    cookie = resp.headers.get("set-cookie", "")
    assert "speakout_sid=" in cookie and "httponly" in cookie.lower() and "samesite=lax" in cookie.lower()
    assert b"SpeakOut" in resp.content


def test_a_forged_cookie_is_replaced_not_trusted(registry, monkeypatch):
    monkeypatch.setattr(main_module, "registry", registry)
    client = TestClient(main_module.app)
    client.cookies.set("speakout_sid", "../../etc/passwd")
    resp = client.get("/health")
    assert "speakout_sid=" in resp.headers.get("set-cookie", "")


def test_stt_without_a_key_says_so(api_env, monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    _, _, client = api_env
    resp = client.post("/api/stt", files={"audio": ("a.webm", b"123", "audio/webm")}, data={"lang": "en"})
    assert resp.status_code == 501


# --------------------------------------------------------------------------- privacy between browsers
def test_two_browsers_never_share_ledgers_or_statements(api_env):
    _, _, a = api_env
    b = second_browser()
    bescom = lambda c: next(x for x in c.get("/api/ledger").json()["bills"] if x["biller_key"] == "bescom")

    turn(a, "Pay BESCOM bill")
    assert turn(a, "Confirm pay")["state"] == "PAYMENT_HANDOFF"
    done = a.post("/api/payment/complete-demo", json={"session_id": "tab-1", "entity_type": "bill", "entity_id": bescom(a)["id"]})
    assert done.status_code == 200

    assert bescom(a)["status"] == "PAID"
    assert bescom(b)["status"] == "UNPAID"

    up = a.post("/api/pdf/load-sample-locked", data={"password": "HARI4821"})
    assert up.status_code == 200
    statement_id = up.json()["statement_id"]
    assert len(a.get("/api/ledger").json()["statements"]) == 2
    assert len(b.get("/api/ledger").json()["statements"]) == 1

    assert a.get(f"/api/pdf/large-print/{statement_id}").status_code == 200
    assert b.get(f"/api/pdf/large-print/{statement_id}").status_code == 404  # not another visitor's statement


def test_mark_paid_twice_changes_nothing_the_second_time(api_env):
    _, _, client = api_env
    bescom = next(x for x in client.get("/api/ledger").json()["bills"] if x["biller_key"] == "bescom")
    body = {"session_id": "tab-1", "entity_type": "bill", "entity_id": bescom["id"], "lang": "en"}
    first = client.post("/api/payment/complete-demo", json=body).json()
    second = client.post("/api/payment/complete-demo", json=body).json()
    assert first["already_paid"] is False and second["already_paid"] is True
    assert second["ledger"]["summary"]["total_cycle_due"] == first["ledger"]["summary"]["total_cycle_due"]


def test_demo_payment_completion_marks_paid_and_updates_cycle_total(api_env):
    _, _, client = api_env
    before = client.get("/api/ledger").json()
    bescom = next(b for b in before["bills"] if b["biller_key"] == "bescom")
    assert turn(client, "Pay BESCOM bill", sid="complete")["state"] == "CONFIRMING_PAYMENT"
    r_conf = turn(client, "Confirm pay", sid="complete")
    assert r_conf["state"] == "PAYMENT_HANDOFF" and "<svg" in r_conf["handoff"]["upi_qr_svg"]
    done = client.post(
        "/api/payment/complete-demo",
        json={"session_id": "complete", "entity_type": "bill", "entity_id": bescom["id"], "lang": "te"},
    )
    assert done.status_code == 200
    body = done.json()
    assert any("\u0c00" <= ch <= "\u0c7f" for ch in body["spoken_confirmation"])
    after = body["ledger"]
    assert after["summary"]["total_cycle_due"] == before["summary"]["total_cycle_due"] - bescom["total_due"]
    assert after["summary"]["unpaid_bill_count"] == before["summary"]["unpaid_bill_count"] - 1


def test_reset_brings_back_the_sample_ledger(api_env):
    _, _, client = api_env
    client.post("/api/pdf/load-sample-locked", data={"password": "HARI4821"})
    assert len(client.get("/api/ledger").json()["statements"]) == 2
    resp = client.post("/api/session/reset", json={"lang": "hi"})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["ledger"]["statements"]) == 1 and body["ledger"]["is_sample_data"] is True
    assert any("\u0900" <= ch <= "\u097f" for ch in body["spoken_confirmation"])
    assert len(client.get("/api/ledger").json()["statements"]) == 1


# --------------------------------------------------------------------------- PDFs over HTTP
def test_mid_confirmation_pdf_upload_invalidates_pending_payment(api_env):
    repo, _, client = api_env
    assert turn(client, "Pay HDFC bill", sid="mutate")["state"] == "SELECTING_PAY_AMOUNT"
    assert turn(client, "Total due", sid="mutate")["state"] == "CONFIRMING_PAYMENT"
    up = client.post(
        "/api/pdf/upload",
        files={"file": ("hdfc.pdf", generate_sample_locked_pdf("HARI4821", total_due=19500), "application/pdf")},
        data={"password": "HARI4821", "lang": "en"},
    )
    assert up.status_code == 200 and up.json()["spoken_confirmation"]
    r3 = turn(client, "Confirm pay", sid="mutate")
    assert r3["handoff"] is None and repo.count_payment_handoffs() == 0


def test_a_bad_due_date_is_refused_and_voice_questions_keep_working(api_env):
    _, _, client = api_env
    up = client.post("/api/pdf/upload", files={"file": ("bad.pdf", make_pdf(BAD_DATE_PDF_LINES), "application/pdf")}, data={"password": ""})
    assert up.status_code == 422 and "calendar date" in up.json()["detail"]
    assert "bills due" in turn(client, "what bills are due this week")["spoken_text"].lower()


def test_oversized_requests_are_refused_before_they_are_read(api_env):
    _, _, client = api_env
    huge_pdf = b"%PDF-1.4" + b"0" * (11 * 1024 * 1024)
    resp = client.post("/api/pdf/upload", files={"file": ("big.pdf", huge_pdf, "application/pdf")}, data={"password": ""})
    assert resp.status_code == 413
    resp = client.post("/api/voice/turn", content=b"x" * (200 * 1024), headers={"Content-Type": "application/json"})
    assert resp.status_code == 413


def test_large_print_download_has_a_safe_filename_and_is_not_cached(api_env):
    _, _, client = api_env
    resp = client.get("/api/pdf/large-print/1")
    assert resp.status_code == 200 and resp.content.startswith(b"%PDF-")
    assert 'filename="SpeakOut_LargePrint_' in resp.headers["content-disposition"]
    assert resp.headers["cache-control"] == "no-store"
    assert client.get("/api/pdf/large-print/9999").status_code == 404


# --------------------------------------------------------------------------- demo billers
def test_demo_billers_are_labelled_as_demo_not_live_data(api_env):
    _, _, client = api_env
    data = client.get("/api/bbps/billers").json()
    assert data["mode"] == "DEMO_BILLERS" and "not live" in data["notice"].lower()


def test_demo_biller_fetch_adds_bill_and_enables_voice_query(api_env):
    _, _, client = api_env
    fetched = client.post(
        "/api/bbps/fetch-bill", json={"biller_key": "icici", "mobile_number": "9876543210", "identifier_last4": "5519"}
    )
    assert fetched.status_code == 200
    body = fetched.json()
    assert body["bill"]["biller_key"] == "icici" and body["bill"]["total_due"] == 8940
    reply = turn(client, "How much is my ICICI card bill?", sid="bbps-voice")
    assert "ICICI Amazon Pay Credit Card" in reply["spoken_text"] and "8,940" in reply["spoken_text"]


def test_demo_loan_fetch_adds_loan_emi_and_updates_counts(api_env):
    _, _, client = api_env
    before = client.get("/api/ledger").json()["summary"]
    fetched = client.post(
        "/api/bbps/fetch-bill",
        json={"biller_key": "tatacapital", "mobile_number": "9876543210", "identifier_last4": "8841", "lang": "te"},
    )
    assert fetched.status_code == 200 and fetched.json()["entity_kind"] == "loan_emi"
    assert any("\u0c00" <= ch <= "\u0c7f" for ch in fetched.json()["spoken_confirmation"])
    after = client.get("/api/ledger").json()["summary"]
    assert after["emi_count"] == before["emi_count"] + 1
    assert after["total_cycle_due"] == before["total_cycle_due"] + 2450
    assert client.post("/api/bbps/fetch-bill", json={"biller_key": "nope", "mobile_number": "9876543210", "identifier_last4": "1234"}).status_code == 404


def test_refetching_a_loan_mid_confirmation_voids_the_confirmation(api_env):
    repo, _, client = api_env
    body = {"biller_key": "tatacapital", "mobile_number": "9876543210", "identifier_last4": "8841"}
    client.post("/api/bbps/fetch-bill", json=body)
    assert turn(client, "pay tata capital", sid="loan-refetch")["state"] == "CONFIRMING_PAYMENT"
    client.post("/api/bbps/fetch-bill", json=body)
    assert turn(client, "confirm pay", sid="loan-refetch")["handoff"] is None
    assert repo.count_payment_handoffs() == 0


# --------------------------------------------------------------------------- voice + scam over HTTP
def test_tap_confirmation_works_once(api_env):
    repo, _, client = api_env
    first = turn(client, "Pay BESCOM bill", sid="tap")
    resp = client.post("/api/payment/confirm-tap", json={"session_id": "tap", "confirm_token": first["confirm_token"]})
    assert resp.status_code == 200 and resp.json()["state"] == "PAYMENT_HANDOFF"
    again = client.post("/api/payment/confirm-tap", json={"session_id": "tap", "confirm_token": first["confirm_token"]})
    assert repo.count_payment_handoffs() == 1 and "already open" in again.json()["spoken_text"].lower()


def test_stt_phonetic_repair_and_alternative_reranking(api_env):
    _, _, client = api_env
    data = turn(client, "what is my best come bill", alternatives=["what is my best come bill", "what is my BESCOM bill"], sid="stt")
    assert "BESCOM" in data["spoken_text"] and "2,180" in data["spoken_text"]


def test_family_handoff_includes_live_bill_details_and_survives_repeat(api_env):
    _, _, client = api_env
    r_fam = turn(client, "ask my son", sid="family")
    assert "HDFC Millennia Credit Card" in r_fam["whatsapp_summary"] and "14,820" in r_fam["whatsapp_summary"]
    r_rep = turn(client, "repeat", sid="family")
    assert r_rep["preserve_ui"] is True and r_rep["whatsapp_url"] == r_fam["whatsapp_url"]
    assert client.post("/api/session/dismiss-handoff", json={"session_id": "family"}).status_code == 200
    assert turn(client, "repeat", sid="family")["whatsapp_url"] is None


def test_voice_language_switching_preserves_ui(api_env):
    _, _, client = api_env
    r_te = turn(client, "Switch to Telugu", sid="lang")
    assert r_te["switched_lang"] == "te" and r_te["preserve_ui"] is True
    r_hi = turn(client, "Hindi mein bolo", lang="te", sid="lang")
    assert r_hi["switched_lang"] == "hi"


def test_scam_endpoint_returns_a_verdict_in_the_chosen_language(api_env):
    _, _, client = api_env
    red = client.post(
        "/api/scam/check",
        json={"text": "Your HDFC account will be suspended today. Click http://hdfc-secure-login.xyz/verify", "lang": "te"},
    ).json()
    assert red["verdict_key"] == "red" and red["risk_score"] >= 75
    assert any("\u0c00" <= ch <= "\u0c7f" for ch in red["verdict"])
    calm = client.post("/api/scam/check", json={"text": "Hello, lunch tomorrow?", "lang": "en"}).json()
    assert calm["verdict_key"] == "cant" and "SAFE" not in calm["verdict"].upper().replace("UNSAFE", "")


def test_tts_falls_back_to_the_browser_voice_when_edge_tts_fails(api_env, monkeypatch):
    from app import tts_service

    tts_service.reset_circuit_breaker()

    async def broken(text, voice):
        raise RuntimeError("blocked")

    monkeypatch.setattr("app.tts_service._fetch_edge_audio", broken)
    _, _, client = api_env
    data = client.post("/api/tts", json={"text": "hello there", "lang": "te"}).json()
    assert data["provider"] == "browser_fallback" and data["audio_base64"] is None
    tts_service.reset_circuit_breaker()


# --------------------------------------------------------------------------- limits
def test_requests_over_the_limit_get_429(api_env, monkeypatch):
    _, _, client = api_env
    monkeypatch.setitem(main_module.LIMITERS, "scam", SlidingWindowLimiter(2, 60))
    statuses = [client.post("/api/scam/check", json={"text": "hello there", "lang": "en"}).status_code for _ in range(3)]
    assert statuses == [200, 200, 429]
