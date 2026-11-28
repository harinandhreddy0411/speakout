import os
import time
import uuid
from collections import defaultdict, deque
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.db import RealBillProtectedError, ist_now, ist_today
from app.owners import OWNER_ID_RE, Owner, OwnerRegistry
from app.pdf_service import (
    MAX_PDF_BYTES,
    PdfValidationError,
    generate_large_print_pdf,
    generate_sample_locked_pdf,
    parse_uploaded_statement,
)
from app.scam_detector import analyze_sms
from app.tts_service import synthesize_speech

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

registry = OwnerRegistry()

app = FastAPI(title="SpeakOut! Voice Financial Companion", version="1.4.0")

OWNER_COOKIE = "speakout_sid"


@app.middleware("http")
async def attach_owner_cookie(request: Request, call_next):
    """Give every browser its own private ledger via a random cookie id."""

    owner_id = request.cookies.get(OWNER_COOKIE, "")
    is_new = not OWNER_ID_RE.fullmatch(owner_id)
    if is_new:
        owner_id = uuid.uuid4().hex
    request.state.owner_id = owner_id
    response = await call_next(request)
    if is_new:
        secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
        response.set_cookie(
            OWNER_COOKIE,
            owner_id,
            httponly=True,
            samesite="lax",
            secure=secure,
            max_age=int(registry.idle_seconds),
        )
    return response


def get_owner(request: Request) -> Owner:
    return registry.get(request.state.owner_id)


_RATE_BUCKETS: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def rate_limit(name: str, max_calls: int, window_seconds: float = 60.0):
    """Small per-IP sliding-window limit so a public link cannot be used as a
    free text-to-speech proxy or hammered with uploads."""

    def dependency(request: Request) -> None:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        ip = forwarded or (request.client.host if request.client else "unknown")
        bucket = _RATE_BUCKETS[(name, ip)]
        now = time.monotonic()
        while bucket and now - bucket[0] > window_seconds:
            bucket.popleft()
        if len(bucket) >= max_calls:
            raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment and try again.")
        bucket.append(now)
        if len(_RATE_BUCKETS) > 5000:
            for key in [k for k, v in _RATE_BUCKETS.items() if not v][:1000]:
                _RATE_BUCKETS.pop(key, None)

    return dependency

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

SARVAM_LANG_MAP: dict[str, str] = {
    "en": "en-IN",
    "hi": "hi-IN",
    "te": "te-IN",
}

BBPS_SANDBOX_CATALOG: dict[str, dict[str, Any]] = {
    "icici": {
        "biller_name": "ICICI Amazon Pay Credit Card",
        "bill_type": "CREDIT_CARD",
        "category": "CREDIT_CARD",
        "total_due": 8940,
        "min_due": 895,
        "days_until_due": 5,
    },
    "axis": {
        "biller_name": "Axis Bank ACE Credit Card",
        "bill_type": "CREDIT_CARD",
        "category": "CREDIT_CARD",
        "total_due": 5280,
        "min_due": 530,
        "days_until_due": 7,
    },
    "kotak": {
        "biller_name": "Kotak League Platinum Card",
        "bill_type": "CREDIT_CARD",
        "category": "CREDIT_CARD",
        "total_due": 4360,
        "min_due": 440,
        "days_until_due": 6,
    },
    "tatacapital": {
        "biller_name": "Tata Capital",
        "item_name": "Tata Capital Home Appliance Loan",
        "bill_type": "LOAN",
        "category": "LOAN",
        "total_due": 2450,
        "min_due": 2450,
        "total_months": 12,
        "paid_months": 7,
        "days_until_due": 5,
    },
    "tatapower": {
        "biller_name": "Tata Power Electricity",
        "bill_type": "UTILITY",
        "category": "UTILITY",
        "total_due": 3420,
        "min_due": 3420,
        "days_until_due": 3,
    },
    "airtel": {
        "biller_name": "Airtel Postpaid Mobile",
        "bill_type": "UTILITY",
        "category": "UTILITY",
        "total_due": 1199,
        "min_due": 1199,
        "days_until_due": 4,
    },
    "jio": {
        "biller_name": "JioFiber Broadband",
        "bill_type": "UTILITY",
        "category": "UTILITY",
        "total_due": 999,
        "min_due": 999,
        "days_until_due": 6,
    },
}


class VoiceTurnRequest(BaseModel):
    session_id: str = Field(default="default-session", min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=1000)
    lang: str = Field(default="en", pattern="^(en|hi|te)$")
    alternatives: list[str] = Field(default_factory=list, max_length=5)


class TapConfirmRequest(BaseModel):
    session_id: str = Field(default="default-session", min_length=1, max_length=128)
    confirm_token: str = Field(min_length=8, max_length=128)


class CompleteDemoPaymentRequest(BaseModel):
    session_id: str = Field(default="default-session", min_length=1, max_length=128)
    entity_type: str = Field(pattern="^(bill|loan_emi)$")
    entity_id: int = Field(ge=1)


class DismissHandoffRequest(BaseModel):
    session_id: str = Field(default="default-session", min_length=1, max_length=128)


class ScamCheckRequest(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    sender_header: str = Field(default="", max_length=64)
    lang: str = Field(default="en", pattern="^(en|hi|te)$")


class BbpsFetchRequest(BaseModel):
    biller_key: str = Field(min_length=2, max_length=32)
    mobile_number: str = Field(pattern=r"^[6-9]\d{9}$")
    identifier_last4: str = Field(pattern=r"^\d{4}$")


class TtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    lang: str = Field(default="en", pattern="^(en|hi|te)$")


def _build_ledger_payload(repo: Any) -> dict[str, Any]:
    bills = repo.get_bills()
    card_emis = repo.get_card_emis()
    loan_emis = repo.get_loan_emis()
    statements = repo.get_statements()

    unpaid_bills = [b for b in bills if b.get("status", "UNPAID") != "PAID"]
    unpaid_loans = [l for l in loan_emis if l.get("status", "UNPAID") != "PAID"]

    unpaid_bills_total = sum(int(b["total_due"]) for b in unpaid_bills)
    unpaid_loans_total = sum(int(l["monthly_amount"]) for l in unpaid_loans)
    total_cycle_due = unpaid_bills_total + unpaid_loans_total

    due_dates = [b["due_date"] for b in unpaid_bills] + [l["due_date"] for l in unpaid_loans]
    next_due_date = min(due_dates) if due_dates else None

    parts: list[str] = []
    if unpaid_bills:
        parts.append(f"{len(unpaid_bills)} unpaid bill{'s' if len(unpaid_bills) != 1 else ''} (₹{unpaid_bills_total:,})")
    if unpaid_loans:
        parts.append(f"{len(unpaid_loans)} standalone loan EMI{'s' if len(unpaid_loans) != 1 else ''} (₹{unpaid_loans_total:,})")
    if card_emis:
        parts.append(f"{len(card_emis)} card EMI{'s' if len(card_emis) != 1 else ''} already included in card bills")
    breakdown_text = " + ".join(parts[:2])
    if len(parts) == 3:
        breakdown_text = f"{breakdown_text} • {parts[2]}" if breakdown_text else parts[2]
    if not breakdown_text:
        breakdown_text = "All bills and loan EMIs are settled for this cycle"

    return {
        "is_sample_data": repo.has_only_sample_data(),
        "summary": {
            "total_cycle_due": total_cycle_due,
            "unpaid_bills_total": unpaid_bills_total,
            "unpaid_loans_total": unpaid_loans_total,
            "unpaid_bill_count": len(unpaid_bills),
            "bill_count": len(bills),
            "unpaid_loan_count": len(unpaid_loans),
            "card_emi_count": len(card_emis),
            "emi_count": len(card_emis) + len(loan_emis),
            "statement_count": len(statements),
            "next_due_date": next_due_date,
            "breakdown_text": breakdown_text,
        },
        "bills": bills,
        "card_emis": card_emis,
        "loan_emis": loan_emis,
        "statements": statements,
    }


@app.get("/")
def serve_index() -> Any:
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"status": "ok", "message": "SpeakOut! API is running. Static UI not yet mounted."}


@app.get("/health")
def health_check() -> dict[str, Any]:
    sarvam_enabled = bool(os.getenv("SARVAM_API_KEY"))
    return {
        "status": "ok",
        "timezone": "Asia/Kolkata",
        "ist_time": ist_now().isoformat(),
        "supported_languages": ["en", "hi", "te"],
        "sarvam_stt_enabled": sarvam_enabled,
        "dependencies": {
            "stt_default": "Sarvam AI Saarika (configured)"
            if sarvam_enabled
            else "Browser Web Speech API (en-IN / hi-IN / te-IN) + 5-Alt Domain Reranker",
            "tts_primary": "edge-tts (6s timeout + cache -> locked female browser fallback)",
            "bbps_mode": "Bharat Connect (BBPS) Local Sandbox (production connects via licensed COU)",
            "sarvam_api": "Configured"
            if sarvam_enabled
            else "Key not set — running in zero-key local/browser mode",
        },
    }


@app.post("/api/stt")
async def transcribe_audio(
    audio: UploadFile = File(...),
    lang: str = Form(default="en"),
) -> dict[str, Any]:
    api_key = os.getenv("SARVAM_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=501,
            detail="SARVAM_API_KEY not configured. Use browser Web Speech API in zero-key mode.",
        )

    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio recording.")

    lang_code = SARVAM_LANG_MAP.get(lang, "en-IN")
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": api_key},
                files={"file": (audio.filename or "recording.webm", audio_bytes, audio.content_type or "audio/webm")},
                data={"language_code": lang_code, "model": "saarika:v2"},
            )
        if resp.status_code != 200:
            raise HTTPException(status_code=502, detail=f"Sarvam STT error ({resp.status_code}).")
        payload = resp.json()
        return {"provider": "sarvam-saarika", "transcript": payload.get("transcript", "").strip()}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Sarvam STT unavailable: {type(exc).__name__}")


@app.get("/api/ledger")
def get_ledger(owner: Owner = Depends(get_owner)) -> dict[str, Any]:
    return _build_ledger_payload(owner.repo)


@app.get("/api/bbps/billers")
def list_bbps_billers() -> dict[str, Any]:
    items = [
        {
            "biller_key": key,
            "biller_name": cfg.get("item_name") or cfg["biller_name"],
            "category": cfg["category"],
            "bill_type": cfg["bill_type"],
        }
        for key, cfg in BBPS_SANDBOX_CATALOG.items()
    ]
    return {
        "mode": "BBPS_SANDBOX",
        "notice": "Bharat Connect (BBPS) Sandbox Simulation. Production connects through an RBI/NPCI-licensed COU as an Agent Institution.",
        "billers": items,
    }


@app.post("/api/bbps/fetch-bill")
def fetch_bbps_bill(payload: BbpsFetchRequest, owner: Owner = Depends(get_owner)) -> dict[str, Any]:
    repo, fsm = owner.repo, owner.fsm
    key = payload.biller_key.strip().lower()
    if key not in BBPS_SANDBOX_CATALOG:
        raise HTTPException(status_code=404, detail=f"Biller '{key}' is not available in the Bharat Connect sandbox.")

    cfg = BBPS_SANDBOX_CATALOG[key]
    due_date = (ist_today() + timedelta(days=cfg["days_until_due"])).isoformat()

    if cfg["bill_type"] == "LOAN":
        saved_loan = repo.upsert_bbps_loan(
            lender_name=cfg["biller_name"],
            item_name=cfg["item_name"],
            monthly_amount=cfg["total_due"],
            total_months=cfg["total_months"],
            paid_months=cfg["paid_months"],
            due_date=due_date,
            account_last4=payload.identifier_last4,
        )
        return {
            "mode": "BBPS_SANDBOX",
            "entity_kind": "loan_emi",
            "bill": {
                "id": saved_loan["id"],
                "biller_key": key,
                "biller_name": f"{saved_loan['lender_name']} — {saved_loan['item_name']}",
                "bill_type": "LOAN",
                "account_last4": payload.identifier_last4,
                "total_due": saved_loan["monthly_amount"],
                "due_date": saved_loan["due_date"],
            },
            "loan": saved_loan,
            "spoken_confirmation": (
                f"Linked {saved_loan['item_name']} with {saved_loan['lender_name']} ending {payload.identifier_last4}. "
                f"Monthly EMI is {saved_loan['monthly_amount']} rupees with {saved_loan['remaining_months']} months left, "
                f"next due on {saved_loan['due_date']}."
            ),
            "notice": "Demo Bharat Connect (BBPS) Loan EMI Fetch using mobile number and last 4 digits.",
        }

    try:
        saved = repo.upsert_bbps_bill(
            biller_name=cfg["biller_name"],
            biller_key=key,
            bill_type=cfg["bill_type"],
            account_last4=payload.identifier_last4,
            total_due=cfg["total_due"],
            min_due=cfg["min_due"],
            due_date=due_date,
        )
    except RealBillProtectedError:
        raise HTTPException(
            status_code=409,
            detail="You already have a bill for this biller from an uploaded statement. "
            "Use 'Delete my data now' first if you want to link the simulated sandbox bill instead.",
        )
    fsm.invalidate_pending_for_bill(saved["id"])

    return {
        "mode": "BBPS_SANDBOX",
        "entity_kind": "bill",
        "bill": saved,
        "spoken_confirmation": (
            f"Linked {saved['biller_name']} ending {saved['account_last4']}. "
            f"Total due is {saved['total_due']} rupees, due on {saved['due_date']}. "
            f"You can now ask about it or pay it by voice."
        ),
        "notice": "Demo Bharat Connect (BBPS) Bill Fetch using mobile number and last 4 digits.",
    }


@app.post("/api/voice/turn")
def voice_turn(
    payload: VoiceTurnRequest,
    owner: Owner = Depends(get_owner),
    _: None = Depends(rate_limit("voice", 240)),
) -> dict[str, Any]:
    repo, fsm = owner.repo, owner.fsm
    ctx = fsm.get_session(payload.session_id)
    best_text = fsm.engine.choose_best_transcript(
        primary_text=payload.text,
        alternatives=payload.alternatives,
        current_state=ctx.state,
        bills=repo.get_bills(),
        card_emis=repo.get_card_emis(),
        loan_emis=repo.get_loan_emis(),
    )
    result = fsm.handle_turn(
        session_id=payload.session_id,
        raw_text=best_text,
        requested_lang=payload.lang,
    )
    out = asdict(result)
    out["resolved_transcript"] = best_text
    return out


@app.post("/api/payment/confirm-tap")
def confirm_payment_tap(payload: TapConfirmRequest, owner: Owner = Depends(get_owner)) -> dict[str, Any]:
    result = owner.fsm.confirm_payment_by_tap(
        session_id=payload.session_id,
        token=payload.confirm_token,
    )
    return asdict(result)


@app.post("/api/payment/complete-demo")
def complete_demo_payment(payload: CompleteDemoPaymentRequest, owner: Owner = Depends(get_owner)) -> dict[str, Any]:
    repo, fsm = owner.repo, owner.fsm
    updated = repo.mark_entity_paid(payload.entity_type, payload.entity_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Bill or loan not found.")
    fsm.clear_session_handoff(payload.session_id)
    ledger = _build_ledger_payload(repo)
    label = updated.get("biller_name") or f"{updated.get('lender_name')} ({updated.get('item_name')})"
    return {
        "status": "PAID",
        "entity_type": payload.entity_type,
        "entity_id": payload.entity_id,
        "spoken_confirmation": (
            f"Marked {label} as paid in demo ledger. "
            f"Your remaining cycle due is now {ledger['summary']['total_cycle_due']} rupees."
        ),
        "ledger": ledger,
    }


@app.post("/api/session/dismiss-handoff")
def dismiss_handoff(payload: DismissHandoffRequest, owner: Owner = Depends(get_owner)) -> dict[str, str]:
    owner.fsm.clear_session_handoff(payload.session_id)
    return {"status": "cleared"}


@app.post("/api/scam/check")
def check_scam(
    payload: ScamCheckRequest,
    _: None = Depends(rate_limit("scam", 120)),
) -> dict[str, Any]:
    result = analyze_sms(payload.text, payload.sender_header, payload.lang)
    return asdict(result)


@app.post("/api/pdf/upload")
async def upload_statement_pdf(
    file: UploadFile = File(...),
    password: str = Form(default=""),
    owner: Owner = Depends(get_owner),
    _: None = Depends(rate_limit("pdf", 20)),
) -> dict[str, Any]:
    repo, fsm = owner.repo, owner.fsm
    # Read one byte past the limit so an oversized file is rejected without
    # loading all of it into memory.
    pdf_bytes = await file.read(MAX_PDF_BYTES + 1)
    try:
        parsed = parse_uploaded_statement(pdf_bytes, password, repo, is_sample=False)
    except PdfValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    fsm.invalidate_pending_for_bill(parsed["bill_id"])
    return parsed


@app.post("/api/pdf/load-sample-locked")
def load_sample_locked_pdf(
    password: str = Form(default="HARI4821"),
    owner: Owner = Depends(get_owner),
    _: None = Depends(rate_limit("pdf", 20)),
) -> dict[str, Any]:
    repo, fsm = owner.repo, owner.fsm
    sample_bytes = generate_sample_locked_pdf(password="HARI4821")
    try:
        parsed = parse_uploaded_statement(sample_bytes, password, repo, is_sample=True)
    except PdfValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    fsm.invalidate_pending_for_bill(parsed["bill_id"])
    return parsed


@app.get("/api/pdf/large-print/{statement_id}")
def download_large_print_pdf(statement_id: int, owner: Owner = Depends(get_owner)) -> Response:
    stmt = owner.repo.get_statement_by_id(statement_id)
    if not stmt:
        raise HTTPException(status_code=404, detail="Statement not found.")
    pdf_bytes = generate_large_print_pdf(stmt)
    filename = f"SpeakOut_LargePrint_{stmt['period_label'].replace(' ', '_')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/tts")
async def text_to_speech(
    payload: TtsRequest,
    _: None = Depends(rate_limit("tts", 120)),
) -> dict[str, Any]:
    return await synthesize_speech(payload.text, payload.lang, timeout_sec=6.0)

@app.delete("/api/session/data")
def delete_my_data(request: Request) -> Response:
    """Wipe this visitor's ledger and uploaded statements right now."""

    registry.delete(request.state.owner_id)
    response = Response(content='{"status":"deleted"}', media_type="application/json")
    response.delete_cookie(OWNER_COOKIE)
    return response
