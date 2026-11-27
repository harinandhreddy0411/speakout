import os
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.db import LedgerRepository, ist_now
from app.pdf_service import (
    PdfValidationError,
    generate_large_print_pdf,
    generate_sample_locked_pdf,
    parse_uploaded_statement,
)
from app.scam_detector import analyze_sms
from app.state_machine import VoiceStateMachine
from app.tts_service import synthesize_speech

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

repo = LedgerRepository()
fsm = VoiceStateMachine(repo)

app = FastAPI(title="SpeakOut! Voice Financial Companion", version="1.0.0")

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class VoiceTurnRequest(BaseModel):
    session_id: str = Field(default="default-session", min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=1000)
    lang: str = Field(default="en", pattern="^(en|hi|te)$")


class TapConfirmRequest(BaseModel):
    session_id: str = Field(default="default-session", min_length=1, max_length=128)
    confirm_token: str = Field(min_length=8, max_length=128)


class ScamCheckRequest(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    sender_header: str = Field(default="", max_length=64)


class TtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    lang: str = Field(default="en", pattern="^(en|hi|te)$")


@app.get("/")
def serve_index() -> Any:
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"status": "ok", "message": "SpeakOut! API is running. Static UI not yet mounted."}


@app.get("/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "timezone": "Asia/Kolkata",
        "ist_time": ist_now().isoformat(),
        "supported_languages": ["en", "hi", "te"],
        "is_sample_data": repo.has_only_sample_data(),
        "dependencies": {
            "stt_default": "Browser Web Speech API (en-IN / hi-IN / te-IN)",
            "stt_optional_whisper": "Disabled (optional compose profile)",
            "tts_primary": "edge-tts (3s timeout -> browser speechSynthesis fallback)",
            "sarvam_api": "Key not set — running in zero-key local/browser mode"
            if not os.getenv("SARVAM_API_KEY")
            else "Configured",
        },
    }


@app.get("/api/ledger")
def get_ledger() -> dict[str, Any]:
    return {
        "is_sample_data": repo.has_only_sample_data(),
        "bills": repo.get_bills(),
        "card_emis": repo.get_card_emis(),
        "loan_emis": repo.get_loan_emis(),
        "statements": repo.get_statements(),
    }


@app.post("/api/voice/turn")
def voice_turn(payload: VoiceTurnRequest) -> dict[str, Any]:
    result = fsm.handle_turn(
        session_id=payload.session_id,
        raw_text=payload.text,
        requested_lang=payload.lang,
    )
    return asdict(result)


@app.post("/api/payment/confirm-tap")
def confirm_payment_tap(payload: TapConfirmRequest) -> dict[str, Any]:
    result = fsm.confirm_payment_by_tap(
        session_id=payload.session_id,
        token=payload.confirm_token,
    )
    return asdict(result)


@app.post("/api/scam/check")
def check_scam(payload: ScamCheckRequest) -> dict[str, Any]:
    result = analyze_sms(payload.text, payload.sender_header)
    return asdict(result)


@app.post("/api/pdf/upload")
async def upload_statement_pdf(
    file: UploadFile = File(...),
    password: str = Form(default=""),
) -> dict[str, Any]:
    pdf_bytes = await file.read()
    try:
        parsed = parse_uploaded_statement(pdf_bytes, password, repo, is_sample=False)
    except PdfValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    fsm.invalidate_pending_for_bill(parsed["bill_id"])
    return parsed


@app.post("/api/pdf/load-sample-locked")
def load_sample_locked_pdf(password: str = Form(default="HARI4821")) -> dict[str, Any]:
    sample_bytes = generate_sample_locked_pdf(password="HARI4821")
    try:
        parsed = parse_uploaded_statement(sample_bytes, password, repo, is_sample=True)
    except PdfValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    fsm.invalidate_pending_for_bill(parsed["bill_id"])
    return parsed


@app.get("/api/pdf/large-print/{statement_id}")
def download_large_print_pdf(statement_id: int) -> Response:
    stmt = repo.get_statement_by_id(statement_id)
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
async def text_to_speech(payload: TtsRequest) -> dict[str, Any]:
    return await synthesize_speech(payload.text, payload.lang, timeout_sec=3.0)