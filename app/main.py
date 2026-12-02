from datetime import date as date_type
from decimal import Decimal
from dataclasses import asdict
import os
import re
import secrets
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Any, Literal

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from app.db import IST, ist_now, ist_today
from app.i18n import t
from app.limits import SlidingWindowLimiter
from app.money import format_inr, paise_to_display, spoken_amount
from app.pdf_service import (
    MAX_PDF_BYTES,
    PdfValidationError,
    generate_large_print_pdf,
    generate_sample_locked_pdf,
    parse_uploaded_statement,
)
from app.sessions import COOKIE_NAME, SID_RE, RateLimited, SessionRegistry, Visitor
from app.tts_service import synthesize_speech

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

registry = SessionRegistry()

app = FastAPI(title="SpeakOut! Voice Financial Companion", version="1.4.0")

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

SARVAM_LANG_MAP: dict[str, str] = {"en": "en-IN", "hi": "hi-IN", "te": "te-IN"}

MAX_JSON_BODY_BYTES = 128 * 1024
MAX_UPLOAD_BODY_BYTES = MAX_PDF_BYTES + 512 * 1024  # PDF plus multipart overhead
MAX_AUDIO_BYTES = 8 * 1024 * 1024
UPLOAD_PATHS = {"/api/pdf/upload": MAX_UPLOAD_BODY_BYTES, "/api/stt": MAX_AUDIO_BYTES + 512 * 1024}

# Per-visitor limits: (max requests, per seconds). Keeps the free-tier server and the TTS proxy safe.
LIMITERS: dict[str, SlidingWindowLimiter] = {
    "turn": SlidingWindowLimiter(120, 60),
    "tts": SlidingWindowLimiter(40, 60),
    "stt": SlidingWindowLimiter(20, 60),
    "upload": SlidingWindowLimiter(6, 60),
    "sample": SlidingWindowLimiter(10, 60),
    "write": SlidingWindowLimiter(60, 60),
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
    lang: str = Field(default="en", pattern="^(en|hi|te)$")


class DismissHandoffRequest(BaseModel):
    session_id: str = Field(default="default-session", min_length=1, max_length=128)


class ResetRequest(BaseModel):
    lang: str = Field(default="en", pattern="^(en|hi|te)$")


Rupees = Annotated[Decimal, Field(gt=0, le=Decimal("10000000"), decimal_places=2)]


class BillIn(BaseModel):
    name: str = Field(min_length=2, max_length=40)
    bill_type: Literal["CREDIT_CARD", "UTILITY"]
    last4: str = Field(pattern=r"^\d{4}$")
    total_due: Rupees
    min_due: Rupees | None = None
    due_date: date_type

    @model_validator(mode="after")
    def _check(self) -> "BillIn":
        if self.bill_type == "UTILITY" or self.min_due is None:
            self.min_due = self.total_due
        if self.min_due > self.total_due:
            raise ValueError("Minimum due cannot be more than the total due")
        return self


class EmiIn(BaseModel):
    kind: Literal["card", "loan"]
    card_bill_id: int | None = None
    lender: str | None = Field(default=None, max_length=40)
    item: str = Field(min_length=2, max_length=40)
    monthly: Rupees
    total_months: int = Field(ge=1, le=120)
    paid_months: int = Field(ge=0, le=120)
    due_date: date_type

    @model_validator(mode="after")
    def _check(self) -> "EmiIn":
        if self.paid_months >= self.total_months:
            raise ValueError("Months already paid must be less than the total months")
        if self.kind == "card" and not self.card_bill_id:
            raise ValueError("Choose the credit card this EMI is on")
        if self.kind == "loan" and len((self.lender or "").strip()) < 2:
            raise ValueError("Enter the lender's name")
        return self


def _paise(amount: Decimal) -> int:
    return int((amount * 100).to_integral_value())



class TtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    lang: str = Field(default="en", pattern="^(en|hi|te)$")


# ------------------------------------------------------------------ plumbing
def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded[:64]
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def session_and_size_guard(request: Request, call_next):
    """Give every browser a private session cookie and reject oversized request bodies early."""
    if request.method in {"POST", "PUT", "PATCH"}:
        limit = UPLOAD_PATHS.get(request.url.path, MAX_JSON_BODY_BYTES)
        declared = request.headers.get("content-length")
        if declared is None and request.url.path in UPLOAD_PATHS:
            return JSONResponse({"detail": "Uploads must declare their size (Content-Length)."}, status_code=411)
        if declared is not None:
            try:
                too_big = int(declared) > limit
            except ValueError:
                too_big = True
            if too_big:
                return JSONResponse({"detail": "Request is too large."}, status_code=413)

    sid = request.cookies.get(COOKIE_NAME, "")
    is_new = not SID_RE.match(sid)
    if is_new:
        sid = secrets.token_urlsafe(32)
    request.state.sid = sid
    response = await call_next(request)
    if is_new:
        secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "") == "https"
        response.set_cookie(COOKIE_NAME, sid, httponly=True, samesite="lax", secure=secure, max_age=60 * 60 * 24, path="/")
    return response


def _visitor(request: Request) -> Visitor:
    try:
        return registry.get_or_create(request.state.sid, _client_ip(request))
    except RateLimited:
        raise HTTPException(status_code=429, detail="Too many new sessions from this address. Please wait a minute.")


def _limit(request: Request, name: str) -> None:
    if not LIMITERS[name].allow(request.state.sid):
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment and try again.")


def _read_capped(upload: UploadFile, limit: int) -> bytes:
    """Read an upload in chunks and stop as soon as it exceeds the limit."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = upload.file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise HTTPException(status_code=413, detail="File exceeds the size limit.")
        chunks.append(chunk)
    return b"".join(chunks)


def _build_ledger_payload(repo) -> dict[str, Any]:
    bills = repo.get_bills()
    card_emis = repo.get_card_emis()
    loan_emis = repo.get_loan_emis()
    statements = repo.get_statements()

    unpaid_bills = [b for b in bills if b.get("status", "UNPAID") != "PAID"]
    unpaid_loans = [l for l in loan_emis if l.get("status", "UNPAID") != "PAID"]

    unpaid_bills_paise = sum(int(b["total_due_paise"]) for b in unpaid_bills)
    unpaid_loans_paise = sum(int(l["monthly_amount_paise"]) for l in unpaid_loans)
    total_cycle_paise = unpaid_bills_paise + unpaid_loans_paise

    due_dates = [b["due_date"] for b in unpaid_bills] + [l["due_date"] for l in unpaid_loans]
    next_due_date = min(due_dates) if due_dates else None

    parts: list[str] = []
    if unpaid_bills:
        parts.append(f"{len(unpaid_bills)} unpaid bill{'s' if len(unpaid_bills) != 1 else ''} ({format_inr(unpaid_bills_paise)})")
    if unpaid_loans:
        parts.append(f"{len(unpaid_loans)} standalone loan EMI{'s' if len(unpaid_loans) != 1 else ''} ({format_inr(unpaid_loans_paise)})")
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
            "total_cycle_due": paise_to_display(total_cycle_paise),
            "unpaid_bills_total": paise_to_display(unpaid_bills_paise),
            "unpaid_loans_total": paise_to_display(unpaid_loans_paise),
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


# -------------------------------------------------------------------- routes
@app.get("/")
def serve_index() -> Any:
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"status": "ok", "message": "SpeakOut! API is running. Static UI not yet mounted."}


@app.get("/health")
def health_check() -> dict[str, Any]:
    sarvam_enabled = bool(os.getenv("SARVAM_API_KEY"))
    now = ist_now()
    return {
        "status": "ok",
        "timezone": getattr(IST, "key", "Asia/Kolkata"),
        "ist_time": now.isoformat(),
        "utc_offset": now.strftime("%z"),
        "supported_languages": ["en", "hi", "te"],
        "active_sessions": registry.count(),
        "sarvam_stt_enabled": sarvam_enabled,
        "dependencies": {
            "stt_default": "Sarvam AI Saarika (configured)"
            if sarvam_enabled
            else "Browser Web Speech API (en-IN / hi-IN / te-IN) + 5-Alt Domain Reranker",
            "tts_primary": "edge-tts (unofficial endpoint; 6s timeout, cache, circuit breaker) -> browser voice fallback",
            "sarvam_api": "Configured" if sarvam_enabled else "Key not set — running in zero-key local/browser mode",
        },
    }


@app.post("/api/stt")
async def transcribe_audio(
    request: Request,
    audio: UploadFile = File(...),
    lang: str = Form(default="en"),
) -> dict[str, Any]:
    api_key = os.getenv("SARVAM_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=501,
            detail="SARVAM_API_KEY not configured. Use browser Web Speech API in zero-key mode.",
        )
    _limit(request, "stt")

    audio_bytes = await audio.read(MAX_AUDIO_BYTES + 1)
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio recording.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio recording is too long.")

    lang_code = SARVAM_LANG_MAP.get(lang, "en-IN")
    model = os.getenv("SARVAM_STT_MODEL", "saarika:v2")  # check Sarvam's docs for the current model name
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": api_key},
                files={"file": (audio.filename or "recording.webm", audio_bytes, audio.content_type or "audio/webm")},
                data={"language_code": lang_code, "model": model},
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
def get_ledger(request: Request) -> dict[str, Any]:
    return _build_ledger_payload(_visitor(request).repo)


@app.post("/api/session/reset")
def reset_session(request: Request, payload: ResetRequest) -> dict[str, Any]:
    _limit(request, "write")
    try:
        visitor = registry.reset(request.state.sid, _client_ip(request))
    except RateLimited:
        raise HTTPException(status_code=429, detail="Too many new sessions from this address. Please wait a minute.")
    return {"status": "reset", "spoken_confirmation": t(payload.lang, "session_reset"), "ledger": _build_ledger_payload(visitor.repo)}


@app.post("/api/voice/turn")
def voice_turn(request: Request, payload: VoiceTurnRequest) -> dict[str, Any]:
    _limit(request, "turn")
    visitor = _visitor(request)
    repo, fsm = visitor.repo, visitor.fsm
    ctx = fsm.get_session(payload.session_id)
    best_text = fsm.engine.choose_best_transcript(
        primary_text=payload.text,
        alternatives=payload.alternatives,
        current_state=ctx.state,
        bills=repo.get_bills(),
        card_emis=repo.get_card_emis(),
        loan_emis=repo.get_loan_emis(),
    )
    result = fsm.handle_turn(session_id=payload.session_id, raw_text=best_text, requested_lang=payload.lang)
    out = asdict(result)
    out["resolved_transcript"] = best_text
    return out


@app.post("/api/payment/confirm-tap")
def confirm_payment_tap(request: Request, payload: TapConfirmRequest) -> dict[str, Any]:
    _limit(request, "write")
    result = _visitor(request).fsm.confirm_payment_by_tap(session_id=payload.session_id, token=payload.confirm_token)
    return asdict(result)


@app.post("/api/payment/complete-demo")
def complete_demo_payment(request: Request, payload: CompleteDemoPaymentRequest) -> dict[str, Any]:
    _limit(request, "write")
    visitor = _visitor(request)
    updated = visitor.repo.mark_entity_paid(payload.entity_type, payload.entity_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Bill or loan not found.")
    visitor.fsm.clear_session_handoff(payload.session_id)
    ledger = _build_ledger_payload(visitor.repo)
    label = updated.get("biller_name") or f"{updated.get('lender_name')} ({updated.get('item_name')})"
    key = "demo_already_paid" if updated.get("already_paid") else "demo_marked_paid"
    return {
        "status": "PAID",
        "already_paid": bool(updated.get("already_paid")),
        "entity_type": payload.entity_type,
        "entity_id": payload.entity_id,
        "spoken_confirmation": t(payload.lang, key, biller=label),
        "ledger": ledger,
    }


@app.post("/api/session/dismiss-handoff")
def dismiss_handoff(request: Request, payload: DismissHandoffRequest) -> dict[str, str]:
    _visitor(request).fsm.clear_session_handoff(payload.session_id)
    return {"status": "cleared"}

# ------------------------------------------------------------ the person's own cards, bills and EMIs
def _ledger_reply(visitor: Visitor) -> dict[str, Any]:
    return {"ok": True, "ledger": _build_ledger_payload(visitor.repo)}


@app.post("/api/bills")
def create_bill(request: Request, payload: BillIn) -> dict[str, Any]:
    _limit(request, "write")
    visitor = _visitor(request)
    visitor.repo.add_bill(payload.name.strip(), payload.bill_type, payload.last4, _paise(payload.total_due),
                          _paise(payload.min_due), payload.due_date.isoformat())
    return _ledger_reply(visitor)


@app.put("/api/bills/{bill_id}")
def edit_bill(request: Request, bill_id: int, payload: BillIn) -> dict[str, Any]:
    _limit(request, "write")
    visitor = _visitor(request)
    row = visitor.repo.update_bill(bill_id, payload.name.strip(), payload.bill_type, payload.last4,
                                   _paise(payload.total_due), _paise(payload.min_due), payload.due_date.isoformat())
    if row is None:
        raise HTTPException(status_code=404, detail="That bill no longer exists.")
    visitor.fsm.invalidate_pending_for_entity("bill", bill_id)
    return _ledger_reply(visitor)


@app.delete("/api/bills/{bill_id}")
def remove_bill(request: Request, bill_id: int) -> dict[str, Any]:
    _limit(request, "write")
    visitor = _visitor(request)
    if not visitor.repo.delete_bill(bill_id):
        raise HTTPException(status_code=404, detail="That bill no longer exists.")
    visitor.fsm.invalidate_pending_for_entity("bill", bill_id)
    return _ledger_reply(visitor)


@app.post("/api/emis")
def create_emi(request: Request, payload: EmiIn) -> dict[str, Any]:
    _limit(request, "write")
    visitor = _visitor(request)
    try:
        if payload.kind == "card":
            visitor.repo.add_card_emi(payload.card_bill_id, payload.item.strip(), _paise(payload.monthly),
                                      payload.total_months, payload.paid_months, payload.due_date.isoformat())
        else:
            visitor.repo.add_loan_emi((payload.lender or "").strip(), payload.item.strip(), _paise(payload.monthly),
                                      payload.total_months, payload.paid_months, payload.due_date.isoformat())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return _ledger_reply(visitor)


@app.put("/api/emis/{kind}/{emi_id}")
def edit_emi(request: Request, kind: Literal["card", "loan"], emi_id: int, payload: EmiIn) -> dict[str, Any]:
    _limit(request, "write")
    visitor = _visitor(request)
    try:
        if kind == "card":
            if payload.kind != "card":
                raise HTTPException(status_code=422, detail="A card EMI must stay on a credit card.")
            ok = visitor.repo.update_card_emi(emi_id, payload.card_bill_id, payload.item.strip(), _paise(payload.monthly),
                                              payload.total_months, payload.paid_months, payload.due_date.isoformat())
        else:
            if payload.kind != "loan":
                raise HTTPException(status_code=422, detail="A loan EMI must stay a loan EMI.")
            ok = visitor.repo.update_loan_emi(emi_id, (payload.lender or "").strip(), payload.item.strip(), _paise(payload.monthly),
                                              payload.total_months, payload.paid_months, payload.due_date.isoformat())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if not ok:
        raise HTTPException(status_code=404, detail="That EMI no longer exists.")
    visitor.fsm.invalidate_pending_for_entity("loan_emi" if kind == "loan" else "bill", emi_id if kind == "loan" else payload.card_bill_id)
    return _ledger_reply(visitor)


@app.delete("/api/emis/{kind}/{emi_id}")
def remove_emi(request: Request, kind: Literal["card", "loan"], emi_id: int) -> dict[str, Any]:
    _limit(request, "write")
    visitor = _visitor(request)
    ok = visitor.repo.delete_card_emi(emi_id) if kind == "card" else visitor.repo.delete_loan_emi(emi_id)
    if not ok:
        raise HTTPException(status_code=404, detail="That EMI no longer exists.")
    if kind == "loan":
        visitor.fsm.invalidate_pending_for_entity("loan_emi", emi_id)
    return _ledger_reply(visitor)


@app.delete("/api/statements/{statement_id}")
def remove_statement(request: Request, statement_id: int) -> dict[str, Any]:
    _limit(request, "write")
    visitor = _visitor(request)
    if not visitor.repo.delete_statement(statement_id):
        raise HTTPException(status_code=404, detail="That statement no longer exists.")
    return _ledger_reply(visitor)


def _unlock_response(parsed: dict[str, Any], lang: str, visitor: Visitor) -> dict[str, Any]:
    visitor.fsm.invalidate_pending_for_bill(parsed["bill_id"])
    parsed["spoken_confirmation"] = t(
        lang, "pdf_unlocked", biller=parsed["biller_name"], amt=spoken_amount(parsed["total_due_paise"], lang)
    )
    return parsed


@app.post("/api/pdf/upload")
def upload_statement_pdf(
    request: Request,
    file: UploadFile = File(...),
    password: str = Form(default="", max_length=128),
    lang: str = Form(default="en"),
) -> dict[str, Any]:
    # A plain `def` endpoint runs in a worker thread, so slow PDF parsing never blocks other visitors.
    _limit(request, "upload")
    visitor = _visitor(request)
    pdf_bytes = _read_capped(file, MAX_PDF_BYTES)
    try:
        parsed = parse_uploaded_statement(pdf_bytes, password, visitor.repo, is_sample=False)
    except PdfValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return _unlock_response(parsed, lang if lang in ("en", "hi", "te") else "en", visitor)


@app.post("/api/pdf/load-sample-locked")
def load_sample_locked_pdf(
    request: Request,
    password: str = Form(default="HARI4821", max_length=128),
    lang: str = Form(default="en"),
) -> dict[str, Any]:
    _limit(request, "sample")
    visitor = _visitor(request)
    sample_bytes = generate_sample_locked_pdf(password="HARI4821")
    try:
        parsed = parse_uploaded_statement(sample_bytes, password, visitor.repo, is_sample=True)
    except PdfValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return _unlock_response(parsed, lang if lang in ("en", "hi", "te") else "en", visitor)


@app.get("/api/pdf/large-print/{statement_id}")
def download_large_print_pdf(request: Request, statement_id: int) -> Response:
    _limit(request, "write")
    stmt = _visitor(request).repo.get_statement_by_id(statement_id)
    if not stmt:
        raise HTTPException(status_code=404, detail="Statement not found.")
    pdf_bytes = generate_large_print_pdf(stmt)
    safe_period = re.sub(r"[^A-Za-z0-9_.-]", "_", stmt["period_label"])[:40] or "statement"
    filename = f"SpeakOut_LargePrint_{safe_period}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


@app.post("/api/tts")
async def text_to_speech(request: Request, payload: TtsRequest) -> dict[str, Any]:
    _limit(request, "tts")
    return await synthesize_speech(payload.text, payload.lang, timeout_sec=6.0)
