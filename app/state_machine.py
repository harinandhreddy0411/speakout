import os
import re
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from reportlab.graphics import renderSVG
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing

from app.db import LedgerRepository, ist_today
from app.intent_engine import IntentEngine, is_pure_anaphoric_pay
from app.i18n import amount_kind, tr
from app.normalizer import amount_to_spoken_words, detect_script_language, format_spoken_date

CONFIRMATION_TTL_SECONDS = 180
PLACEHOLDER_VPA = "speakout.demo@upi"
MAX_SESSIONS_PER_OWNER = 50


def configured_demo_vpa() -> str:
    """Payee VPA for the demo handoff.

    Set SPEAKOUT_DEMO_VPA to your OWN test VPA to get a link that carries the
    real bill amount.  Without it the link uses a placeholder payee and Rs 1.00
    so that scanning it can never send a real bill amount to a stranger.
    """

    return os.getenv("SPEAKOUT_DEMO_VPA", "").strip()


def window_days_overdue(due_iso: str, today: date) -> int:
    return (today - date.fromisoformat(due_iso)).days


def resolve_window(code: str | None, today: date) -> tuple[date, date] | None:
    """Turn an intent time-window code into an inclusive date range."""

    if not code or code in {"overdue", "past"}:
        return None
    if code == "today":
        return today, today
    if code == "tomorrow":
        return today + timedelta(days=1), today + timedelta(days=1)
    if code == "day_after_tomorrow":
        return today + timedelta(days=2), today + timedelta(days=2)
    if code == "this_week":
        return today, today + timedelta(days=6)
    if code == "next_week":
        return today + timedelta(days=7), today + timedelta(days=13)
    if code == "weekend":
        wd = today.weekday()
        if wd == 5:
            return today, today + timedelta(days=1)
        if wd == 6:
            return today, today
        sat = today + timedelta(days=5 - wd)
        return sat, sat + timedelta(days=1)
    if code.startswith("weekday:"):
        target = int(code.split(":", 1)[1])
        day = today + timedelta(days=(target - today.weekday()) % 7)
        return day, day
    if code in {"this_month", "next_month"} or code.startswith("month:"):
        if code == "this_month":
            year, month = today.year, today.month
            start = today
        else:
            if code == "next_month":
                month = 1 if today.month == 12 else today.month + 1
                year = today.year + 1 if today.month == 12 else today.year
            else:
                month = int(code.split(":", 1)[1])
                year = today.year if month >= today.month else today.year + 1
            start = date(year, month, 1)
        end = (date(year + (month == 12), (month % 12) + 1, 1)) - timedelta(days=1)
        return start, end
    return None

LANGUAGE_CONFIRM_TEXT: dict[str, str] = {
    "en": "Switched to Indian English. Ask about your bills, EMIs, or statements.",
    "hi": "भाषा हिंदी में बदल दी गई है। आप अपने बिल या ईएमआई के बारे में पूछ सकते हैं।",
    "te": "భాష తెలుగులోకి మార్చబడింది. మీ బిల్లులు లేదా ఈఎంఐ గురించి అడగండి.",
}


def build_upi_qr_svg(upi_uri: str, size: int = 180) -> str:
    try:
        widget = qr.QrCodeWidget(upi_uri)
        bounds = widget.getBounds()
        width = bounds[2] - bounds[0]
        height = bounds[3] - bounds[1]
        drawing = Drawing(
            size,
            size,
            transform=[size / width, 0, 0, size / height, 0, 0],
        )
        drawing.add(widget)
        return renderSVG.drawToString(drawing)
    except Exception:
        return ""


@dataclass
class PendingPayment:
    entity_type: str
    entity_id: int
    entity_version: int
    biller_name: str
    account_last4: str
    amount: int
    amount_type: str
    due_date: str
    created_at_epoch: float
    idempotency_token: str
    confirmed: bool = False
    handoff_payload: dict[str, Any] | None = None


@dataclass
class SessionContext:
    state: str = "IDLE"
    lang: str = "en"
    active_entity_type: str | None = None
    active_entity_id: int | None = None
    pending_candidates: list[dict[str, Any]] = field(default_factory=list)
    pending_bill_for_amount: dict[str, Any] | None = None
    pending_payment: PendingPayment | None = None
    failed_voice_turns: int = 0
    last_spoken: str = ""
    last_whatsapp_url: str | None = None
    last_whatsapp_summary: str | None = None
    last_statement_id: int | None = None


@dataclass
class TurnResponse:
    state: str
    intent: str
    spoken_text: str
    display_text: str
    lang: str
    show_fallback_cards: bool = False
    requires_confirm_twin: bool = False
    confirm_token: str | None = None
    confirm_expires_at: float | None = None
    handoff: dict[str, Any] | None = None
    whatsapp_url: str | None = None
    whatsapp_summary: str | None = None
    statement_id: int | None = None
    open_file_picker: bool = False
    preserve_ui: bool = False
    switched_lang: str | None = None
    is_sample_data: bool = True


class VoiceStateMachine:
    def __init__(self, repo: LedgerRepository) -> None:
        self.repo = repo
        self.engine = IntentEngine()
        self.sessions: dict[str, SessionContext] = {}

    def get_session(self, session_id: str) -> SessionContext:
        if session_id not in self.sessions:
            if len(self.sessions) >= MAX_SESSIONS_PER_OWNER:
                # Drop the oldest idle conversation; never one waiting on a payment.
                for key in list(self.sessions):
                    if not self.sessions[key].pending_payment:
                        del self.sessions[key]
                        break
            self.sessions[session_id] = SessionContext()
        return self.sessions[session_id]

    def invalidate_pending_for_bill(self, bill_id: int) -> None:
        for ctx in self.sessions.values():
            if (
                ctx.pending_payment
                and ctx.pending_payment.entity_type == "bill"
                and ctx.pending_payment.entity_id == bill_id
            ):
                ctx.pending_payment = None
                ctx.state = "IDLE"

    def clear_session_handoff(self, session_id: str) -> None:
        ctx = self.get_session(session_id)
        ctx.pending_payment = None
        ctx.pending_bill_for_amount = None
        ctx.last_whatsapp_url = None
        ctx.last_whatsapp_summary = None
        ctx.state = "IDLE"

    def handle_turn(self, session_id: str, raw_text: str, requested_lang: str = "en") -> TurnResponse:
        ctx = self.get_session(session_id)
        lang = detect_script_language(raw_text, default_lang=requested_lang)
        ctx.lang = lang

        bills = self.repo.get_bills()
        card_emis = self.repo.get_card_emis()
        loan_emis = self.repo.get_loan_emis()
        is_sample = self.repo.has_only_sample_data()

        parsed = self.engine.parse(raw_text, ctx.state, bills, card_emis, loan_emis)

        if parsed.intent == "SWITCH_LANGUAGE" and parsed.target_lang:
            ctx.lang = parsed.target_lang
            msg = LANGUAGE_CONFIRM_TEXT.get(parsed.target_lang, LANGUAGE_CONFIRM_TEXT["en"])
            return self._reply(
                ctx,
                "SWITCH_LANGUAGE",
                msg,
                is_sample,
                preserve_ui=True,
                switched_lang=parsed.target_lang,
            )

        if parsed.intent == "CANCEL":
            ctx.state = "IDLE"
            ctx.pending_candidates = []
            ctx.pending_bill_for_amount = None
            ctx.pending_payment = None
            ctx.last_whatsapp_url = None
            ctx.last_whatsapp_summary = None
            ctx.failed_voice_turns = 0
            return self._reply(ctx, "CANCEL", tr("cancelled", ctx.lang), is_sample)

        if parsed.intent == "REPEAT":
            text = ctx.last_spoken or "SpeakOut is ready. Ask about your bills or EMIs."
            pending = ctx.pending_payment
            expires_at = (
                pending.created_at_epoch + CONFIRMATION_TTL_SECONDS
                if pending and not pending.confirmed and ctx.state == "CONFIRMING_PAYMENT"
                else None
            )
            return self._reply(
                ctx,
                "REPEAT",
                text,
                is_sample,
                requires_confirm_twin=bool(pending and not pending.confirmed and ctx.state == "CONFIRMING_PAYMENT"),
                confirm_token=pending.idempotency_token if pending and not pending.confirmed and ctx.state == "CONFIRMING_PAYMENT" else None,
                confirm_expires_at=expires_at,
                handoff=pending.handoff_payload if pending and pending.confirmed else None,
                whatsapp_url=ctx.last_whatsapp_url if ctx.state == "FAMILY_HANDOFF" else None,
                whatsapp_summary=ctx.last_whatsapp_summary if ctx.state == "FAMILY_HANDOFF" else None,
                statement_id=ctx.last_statement_id,
                preserve_ui=True,
            )

        if parsed.intent == "ASK_FAMILY":
            return self._handle_family_handoff(ctx, bills, card_emis, loan_emis, is_sample)

        if parsed.intent == "CONFIRM_PAY":
            return self._handle_confirm_pay(ctx, is_sample)

        if parsed.intent == "INVALID_CONFIRM":
            pending = ctx.pending_payment
            return self._reply(
                ctx,
                "INVALID_CONFIRM",
                tr("confirm_invalid", ctx.lang),
                is_sample,
                requires_confirm_twin=bool(pending),
                confirm_token=pending.idempotency_token if pending else None,
                confirm_expires_at=(pending.created_at_epoch + CONFIRMATION_TTL_SECONDS) if pending else None,
            )

        if parsed.intent == "SELECT_PAY_AMOUNT" and ctx.state == "SELECTING_PAY_AMOUNT":
            return self._handle_select_pay_amount(ctx, parsed.pay_amount_type or "TOTAL", is_sample)

        if parsed.intent == "DISAMBIGUATE_CHOICE" and ctx.state == "DISAMBIGUATING":
            return self._handle_disambiguation_choice(ctx, parsed, is_sample)

        ctx.last_whatsapp_url = None
        ctx.last_whatsapp_summary = None

        if parsed.unknown_biller:
            ctx.state = "IDLE"
            ctx.active_entity_type = None
            ctx.active_entity_id = None
            return self._reply(
                ctx,
                parsed.intent,
                tr("unknown_biller", ctx.lang, name=parsed.unknown_biller),
                is_sample,
            )

        if parsed.intent == "QUERY_EMI":
            return self._handle_query_emi(ctx, parsed, card_emis, loan_emis, is_sample)

        if parsed.intent == "QUERY_BILLS_DUE":
            return self._handle_query_bills_due(ctx, parsed, bills, is_sample)

        if parsed.intent == "INITIATE_PAY":
            return self._handle_initiate_pay(ctx, parsed, bills, card_emis, loan_emis, is_sample)

        if parsed.intent == "PRINT_STATEMENT":
            return self._handle_print_statement(ctx, parsed, is_sample)

        if parsed.intent == "CHECK_SCAM":
            return self._reply(
                ctx,
                "CHECK_SCAM",
                "Open Scam SMS Shield to paste the suspicious message and verify it aloud.",
                is_sample,
            )

        ctx.failed_voice_turns += 1
        show_cards = ctx.failed_voice_turns >= 2
        msg = tr("no_intent_cards" if show_cards else "no_intent", ctx.lang)
        return self._reply(ctx, "NO_INTENT", msg, is_sample, show_fallback_cards=show_cards)

    def confirm_payment_by_tap(self, session_id: str, token: str) -> TurnResponse:
        ctx = self.get_session(session_id)
        is_sample = self.repo.has_only_sample_data()
        if not ctx.pending_payment or ctx.pending_payment.idempotency_token != token:
            return self._reply(
                ctx,
                "CONFIRM_PAY",
                "There is no active payment waiting for confirmation.",
                is_sample,
            )
        return self._handle_confirm_pay(ctx, is_sample)

    @staticmethod
    def _has_token(item_query: str | None, label: str) -> bool:
        """Whole-word match so "ac" never matches inside "Macbook"."""

        return bool(item_query) and bool(re.search(rf"\b{re.escape(item_query)}\b", label.lower()))

    def _handle_query_emi(
        self,
        ctx: SessionContext,
        parsed: Any,
        card_emis: list[dict[str, Any]],
        loan_emis: list[dict[str, Any]],
        is_sample: bool,
    ) -> TurnResponse:
        matches: list[dict[str, Any]] = []

        for e in card_emis:
            name_l = e["merchant_name"].lower()
            biller_l = e["biller_key"].lower()
            if parsed.item_query and self._has_token(parsed.item_query, name_l):
                matches.append({"kind": "card_emi", "data": e})
            elif parsed.biller_query and parsed.biller_query == biller_l and not parsed.item_query:
                matches.append({"kind": "card_emi", "data": e})

        for l in loan_emis:
            name_l = f"{l['lender_name']} {l['item_name']}".lower()
            if parsed.item_query and self._has_token(parsed.item_query, name_l):
                matches.append({"kind": "loan_emi", "data": l})
            elif parsed.biller_query and parsed.biller_query in name_l and not parsed.item_query:
                matches.append({"kind": "loan_emi", "data": l})

        if not matches and not parsed.biller_query and not parsed.item_query:
            for e in card_emis:
                matches.append({"kind": "card_emi", "data": e})
            for l in loan_emis:
                matches.append({"kind": "loan_emi", "data": l})

        if not matches:
            ctx.state = "IDLE"
            ctx.active_entity_type = None
            ctx.active_entity_id = None
            return self._reply(ctx, "QUERY_EMI", tr("emi_not_found", ctx.lang), is_sample)

        if len(matches) > 1:
            ctx.state = "DISAMBIGUATING"
            ctx.pending_candidates = matches
            ctx.active_entity_type = None
            ctx.active_entity_id = None
            names = [
                f"{idx + 1}: {m['data'].get('merchant_name') or m['data'].get('item_name')}"
                for idx, m in enumerate(matches)
            ]
            spoken = tr("disambig_prompt", ctx.lang, n=len(matches), names=", ".join(names))
            return self._reply(ctx, "QUERY_EMI", spoken, is_sample)

        return self._describe_single_emi(ctx, matches[0], is_sample)

    def _describe_single_emi(self, ctx: SessionContext, item: dict[str, Any], is_sample: bool) -> TurnResponse:
        ctx.state = "IDLE"
        ctx.pending_candidates = []
        ctx.failed_voice_turns = 0
        data = item["data"]
        today = ist_today()
        due = format_spoken_date(data["due_date"], ctx.lang, today)

        if item["kind"] == "card_emi":
            ctx.active_entity_type = "card_emi"
            ctx.active_entity_id = data["id"]
            amt = amount_to_spoken_words(data["monthly_amount"], ctx.lang)
            if data["remaining_months"] is None:
                spoken = tr("emi_card_no_tenure", ctx.lang, item=data["merchant_name"], biller=data["biller_name"], amt=amt, date=due)
            else:
                spoken = tr(
                    "emi_card_tenure",
                    ctx.lang,
                    item=data["merchant_name"],
                    biller=data["biller_name"],
                    months=data["remaining_months"],
                    amt=amt,
                    date=due,
                )
            return self._reply(ctx, "QUERY_EMI", spoken, is_sample)

        ctx.active_entity_type = "loan_emi"
        ctx.active_entity_id = data["id"]
        amt = amount_to_spoken_words(data["monthly_amount"], ctx.lang)
        spoken = tr(
            "emi_loan",
            ctx.lang,
            item=data["item_name"],
            lender=data["lender_name"],
            months=data["remaining_months"],
            amt=amt,
            date=due,
        )
        return self._reply(ctx, "QUERY_EMI", spoken, is_sample)

    def _handle_disambiguation_choice(self, ctx: SessionContext, parsed: Any, is_sample: bool) -> TurnResponse:
        candidates = ctx.pending_candidates
        chosen = None

        idx = parsed.choice_index
        if idx is not None:
            if idx == -1:  # "the last one"
                idx = len(candidates) - 1
            if 0 <= idx < len(candidates):
                chosen = candidates[idx]
        elif parsed.item_query:
            hits = [
                c
                for c in candidates
                if self._has_token(
                    parsed.item_query,
                    c["data"].get("merchant_name") or c["data"].get("item_name") or "",
                )
            ]
            # Never guess: an item word that matches two candidates is still ambiguous.
            if len(hits) == 1:
                chosen = hits[0]

        if not chosen:
            names = [c["data"].get("merchant_name") or c["data"].get("item_name") for c in candidates]
            return self._reply(
                ctx,
                "DISAMBIGUATE_CHOICE",
                tr("disambig_reprompt", ctx.lang, names=" / ".join(names)),
                is_sample,
            )

        return self._describe_single_emi(ctx, chosen, is_sample)

    def _handle_query_bills_due(
        self,
        ctx: SessionContext,
        parsed: Any,
        bills: list[dict[str, Any]],
        is_sample: bool,
    ) -> TurnResponse:
        today = ist_today()
        lang = ctx.lang
        window = parsed.time_window
        ctx.state = "IDLE"
        ctx.failed_voice_turns = 0

        if window == "past":
            ctx.active_entity_type = None
            ctx.active_entity_id = None
            return self._reply(ctx, "QUERY_BILLS_DUE", tr("window_past", lang), is_sample)

        unpaid = [b for b in bills if b.get("status", "UNPAID") != "PAID"]

        if parsed.biller_query:
            exact = [b for b in bills if b["biller_key"].lower() == parsed.biller_query]
            if exact and all(b.get("status") == "PAID" for b in exact):
                b = exact[0]
                return self._reply(
                    ctx,
                    "QUERY_BILLS_DUE",
                    tr("bill_paid", lang, biller=b["biller_name"], last4=b["account_last4"]),
                    is_sample,
                )
            unpaid = [b for b in unpaid if b["biller_key"].lower() == parsed.biller_query]

        unpaid.sort(key=lambda b: b["due_date"])
        overdue = [b for b in unpaid if date.fromisoformat(b["due_date"]) < today]
        upcoming = [b for b in unpaid if date.fromisoformat(b["due_date"]) >= today]

        rng = resolve_window(window, today)
        in_window = upcoming if (rng is None and window != "overdue") else []
        if rng is not None:
            in_window = [b for b in upcoming if rng[0] <= date.fromisoformat(b["due_date"]) <= rng[1]]

        # A late bill is the thing most worth hearing about, so it is announced for
        # every "right now" style question, not silently dropped from the list.
        surface_overdue = window in {None, "overdue", "today", "tomorrow", "this_week", "this_month"}
        show_overdue = overdue if surface_overdue else []
        items = show_overdue + ([] if window == "overdue" else in_window)

        if not items:
            ctx.active_entity_type = None
            ctx.active_entity_id = None
            key = "bills_none_overdue" if window == "overdue" else "bills_none"
            return self._reply(ctx, "QUERY_BILLS_DUE", tr(key, lang), is_sample)

        def part(b: dict[str, Any]) -> str:
            amt = amount_to_spoken_words(b["total_due"], lang)
            if b in show_overdue:
                return tr("bill_part_overdue", lang, biller=b["biller_name"], amt=amt, days=window_days_overdue(b["due_date"], today))
            return tr("bill_part", lang, biller=b["biller_name"], amt=amt, date=format_spoken_date(b["due_date"], lang, today))

        if len(items) == 1:
            b = items[0]
            ctx.active_entity_type = "bill"
            ctx.active_entity_id = b["id"]
            amt = amount_to_spoken_words(b["total_due"], lang)
            due = format_spoken_date(b["due_date"], lang, today)
            if b in show_overdue:
                spoken = tr(
                    "bills_single_overdue",
                    lang,
                    biller=b["biller_name"],
                    last4=b["account_last4"],
                    days=window_days_overdue(b["due_date"], today),
                    amt=amt,
                    date=due,
                )
            else:
                spoken = tr("bills_single", lang, biller=b["biller_name"], last4=b["account_last4"], amt=amt, date=due)
            return self._reply(ctx, "QUERY_BILLS_DUE", spoken, is_sample)

        ctx.active_entity_type = None
        ctx.active_entity_id = None
        parts = "; ".join(part(b) for b in items)
        if show_overdue and not in_window and window != "overdue":
            spoken = tr("bills_none_but_overdue", lang, parts=parts)
        else:
            spoken = tr("bills_multi", lang, n=len(items), parts=parts)
        return self._reply(ctx, "QUERY_BILLS_DUE", spoken, is_sample)

    def _handle_initiate_pay(
        self,
        ctx: SessionContext,
        parsed: Any,
        bills: list[dict[str, Any]],
        card_emis: list[dict[str, Any]],
        loan_emis: list[dict[str, Any]],
        is_sample: bool,
    ) -> TurnResponse:
        target_bill = None
        target_loan = None

        if parsed.biller_query:
            for b in bills:
                if b["biller_key"].lower() == parsed.biller_query:
                    target_bill = b
                    break
            if not target_bill:
                for l in loan_emis:
                    if parsed.biller_query in l["lender_name"].lower():
                        target_loan = l
                        break
        elif parsed.item_query:
            for e in card_emis:
                if self._has_token(parsed.item_query, e["merchant_name"]):
                    parent = self.repo.get_bill_by_id(e["card_bill_id"])
                    if parent:
                        ctx.state = "SELECTING_PAY_AMOUNT"
                        ctx.pending_bill_for_amount = parent
                        tot = amount_to_spoken_words(parent["total_due"], ctx.lang)
                        mn = amount_to_spoken_words(parent["min_due"], ctx.lang)
                        spoken = tr("pay_amount_emi", ctx.lang, item=e["merchant_name"], biller=parent["biller_name"], tot=tot, mn=mn)
                        return self._reply(ctx, "INITIATE_PAY", spoken, is_sample)
            for l in loan_emis:
                if self._has_token(parsed.item_query, l["item_name"]):
                    target_loan = l
                    break
        elif is_pure_anaphoric_pay(parsed.normalized_text):
            if ctx.active_entity_type == "bill" and ctx.active_entity_id:
                target_bill = self.repo.get_bill_by_id(ctx.active_entity_id)
            elif ctx.active_entity_type == "loan_emi" and ctx.active_entity_id:
                target_loan = self.repo.get_loan_emi_by_id(ctx.active_entity_id)
            elif ctx.active_entity_type == "card_emi" and ctx.active_entity_id:
                for e in card_emis:
                    if e["id"] == ctx.active_entity_id:
                        parent = self.repo.get_bill_by_id(e["card_bill_id"])
                        if parent:
                            ctx.state = "SELECTING_PAY_AMOUNT"
                            ctx.pending_bill_for_amount = parent
                            tot = amount_to_spoken_words(parent["total_due"], ctx.lang)
                            mn = amount_to_spoken_words(parent["min_due"], ctx.lang)
                            spoken = tr("pay_amount_emi", ctx.lang, item=e["merchant_name"], biller=parent["biller_name"], tot=tot, mn=mn)
                            return self._reply(ctx, "INITIATE_PAY", spoken, is_sample)

        if target_bill:
            if target_bill.get("status") == "PAID":
                return self._reply(
                    ctx,
                    "INITIATE_PAY",
                    tr("bill_paid", ctx.lang, biller=target_bill["biller_name"], last4=target_bill["account_last4"]),
                    is_sample,
                )
            if target_bill["bill_type"] == "CREDIT_CARD" and target_bill["total_due"] != target_bill["min_due"]:
                ctx.state = "SELECTING_PAY_AMOUNT"
                ctx.pending_bill_for_amount = target_bill
                tot = amount_to_spoken_words(target_bill["total_due"], ctx.lang)
                mn = amount_to_spoken_words(target_bill["min_due"], ctx.lang)
                spoken = tr(
                    "pay_amount_card",
                    ctx.lang,
                    biller=target_bill["biller_name"],
                    last4=target_bill["account_last4"],
                    tot=tot,
                    mn=mn,
                )
                return self._reply(ctx, "INITIATE_PAY", spoken, is_sample)
            return self._enter_confirm_payment(
                ctx,
                entity_type="bill",
                entity_id=target_bill["id"],
                entity_version=target_bill["version"],
                biller_name=target_bill["biller_name"],
                account_last4=target_bill["account_last4"],
                amount=target_bill["total_due"],
                amount_type="TOTAL",
                due_date=target_bill["due_date"],
                is_sample=is_sample,
            )

        if target_loan:
            if target_loan.get("status") == "PAID":
                return self._reply(
                    ctx,
                    "INITIATE_PAY",
                    f"{target_loan['lender_name']} ({target_loan['item_name']}) is already marked as paid for this cycle.",
                    is_sample,
                )
            return self._enter_confirm_payment(
                ctx,
                entity_type="loan_emi",
                entity_id=target_loan["id"],
                entity_version=target_loan["version"],
                biller_name=f"{target_loan['lender_name']} ({target_loan['item_name']})",
                account_last4="LOAN",
                amount=target_loan["monthly_amount"],
                amount_type="EMI_INSTALMENT",
                due_date=target_loan["due_date"],
                is_sample=is_sample,
            )

        return self._reply(
            ctx,
            "INITIATE_PAY",
            tr("pay_which", ctx.lang),
            is_sample,
        )

    def _handle_select_pay_amount(self, ctx: SessionContext, amount_type: str, is_sample: bool) -> TurnResponse:
        bill = ctx.pending_bill_for_amount
        if not bill:
            ctx.state = "IDLE"
            return self._reply(ctx, "SELECT_PAY_AMOUNT", "Please say which bill you want to pay first.", is_sample)

        live_bill = self.repo.get_bill_by_id(bill["id"])
        if not live_bill:
            ctx.state = "IDLE"
            return self._reply(ctx, "SELECT_PAY_AMOUNT", "That bill is no longer available.", is_sample)

        amount = live_bill["min_due"] if amount_type == "MINIMUM" else live_bill["total_due"]
        ctx.pending_bill_for_amount = None
        return self._enter_confirm_payment(
            ctx,
            entity_type="bill",
            entity_id=live_bill["id"],
            entity_version=live_bill["version"],
            biller_name=live_bill["biller_name"],
            account_last4=live_bill["account_last4"],
            amount=amount,
            amount_type=amount_type,
            due_date=live_bill["due_date"],
            is_sample=is_sample,
        )

    def _enter_confirm_payment(
        self,
        ctx: SessionContext,
        entity_type: str,
        entity_id: int,
        entity_version: int,
        biller_name: str,
        account_last4: str,
        amount: int,
        amount_type: str,
        due_date: str,
        is_sample: bool,
    ) -> TurnResponse:
        token = str(uuid.uuid4())
        now_epoch = time.time()
        ctx.state = "CONFIRMING_PAYMENT"
        ctx.pending_payment = PendingPayment(
            entity_type=entity_type,
            entity_id=entity_id,
            entity_version=entity_version,
            biller_name=biller_name,
            account_last4=account_last4,
            amount=amount,
            amount_type=amount_type,
            due_date=due_date,
            created_at_epoch=now_epoch,
            idempotency_token=token,
        )
        amt_spoken = amount_to_spoken_words(amount, ctx.lang)
        spoken = tr(
            "confirm_prompt",
            ctx.lang,
            kind=amount_kind(amount_type, ctx.lang),
            amt=amt_spoken,
            biller=biller_name,
            date=format_spoken_date(due_date, ctx.lang, ist_today()),
        )
        return self._reply(
            ctx,
            "INITIATE_PAY",
            spoken,
            is_sample,
            requires_confirm_twin=True,
            confirm_token=token,
            confirm_expires_at=now_epoch + CONFIRMATION_TTL_SECONDS,
        )

    def _handle_confirm_pay(self, ctx: SessionContext, is_sample: bool) -> TurnResponse:
        pending = ctx.pending_payment
        if pending and pending.confirmed and pending.handoff_payload and ctx.state == "PAYMENT_HANDOFF":
            return self._reply(
                ctx,
                "CONFIRM_PAY",
                "This payment handoff is already open. No duplicate payment was created.",
                is_sample,
                handoff=pending.handoff_payload,
            )

        if ctx.state != "CONFIRMING_PAYMENT" or not pending:
            return self._reply(
                ctx,
                "CONFIRM_PAY",
                tr("confirm_none", ctx.lang),
                is_sample,
            )

        if (time.time() - pending.created_at_epoch) > CONFIRMATION_TTL_SECONDS:
            ctx.state = "IDLE"
            ctx.pending_payment = None
            return self._reply(
                ctx,
                "CONFIRM_PAY",
                "That payment confirmation expired after 3 minutes for your safety. Please ask to pay again.",
                is_sample,
            )

        if pending.entity_type == "bill":
            live = self.repo.get_bill_by_id(pending.entity_id)
            if not live or live["version"] != pending.entity_version:
                ctx.state = "IDLE"
                ctx.pending_payment = None
                return self._reply(
                    ctx,
                    "CONFIRM_PAY",
                    "This bill was updated while you were confirming. For safety, confirmation was cancelled. Please check the updated amount first.",
                    is_sample,
                )

        custom_vpa = configured_demo_vpa()
        payee_vpa = custom_vpa or PLACEHOLDER_VPA
        # Without an owner-configured test VPA the link carries Rs 1.00, never the
        # real bill amount, so a stranger's UPI id can never receive a real bill.
        link_amount = pending.amount if custom_vpa else 1
        note = urllib.parse.quote(f"SpeakOut Demo {pending.biller_name}")
        upi_uri = (
            f"upi://pay?pa={urllib.parse.quote(payee_vpa, safe='@.-_')}&pn=SpeakOut%20Demo%20Test"
            f"&am={link_amount:.2f}&cu=INR&tn={note}&tr={pending.idempotency_token.replace('-', '')[:24]}"
        )
        record = self.repo.record_payment_handoff(
            idempotency_token=pending.idempotency_token,
            entity_type=pending.entity_type,
            entity_id=pending.entity_id,
            biller_name=pending.biller_name,
            amount=pending.amount,
            amount_type=pending.amount_type,
            upi_uri=upi_uri,
        )

        if custom_vpa:
            mode_notice = (
                "TEST handoff: the payee is the test UPI ID configured by this app's host, "
                "not the biller. Production routes through Bharat Connect (BBPS)."
            )
        else:
            mode_notice = (
                f"DEMO handoff: this link pays Rs 1.00 to a placeholder test ID, not the biller. "
                f"The real bill amount of Rs {pending.amount:,} is what production would pay "
                f"through Bharat Connect (BBPS)."
            )

        handoff_payload = {
            "idempotency_token": record["idempotency_token"],
            "entity_type": pending.entity_type,
            "entity_id": pending.entity_id,
            "biller_name": pending.biller_name,
            "account_last4": pending.account_last4,
            "amount": pending.amount,
            "amount_type": pending.amount_type,
            "link_amount": link_amount,
            "payee_vpa": payee_vpa,
            "upi_uri": upi_uri,
            "upi_qr_svg": build_upi_qr_svg(upi_uri),
            "mode_notice": mode_notice,
            "ios_notice": (
                "Enter your UPI PIN only inside your trusted UPI app. On iPhone, if the link opens "
                "WhatsApp instead of a payment app, scan the QR from another device."
            ),
        }
        pending.confirmed = True
        pending.handoff_payload = handoff_payload
        ctx.state = "PAYMENT_HANDOFF"

        amt_spoken = amount_to_spoken_words(pending.amount, ctx.lang)
        spoken = tr("confirm_done", ctx.lang, biller=pending.biller_name, amt=amt_spoken)
        return self._reply(ctx, "CONFIRM_PAY", spoken, is_sample, handoff=handoff_payload)

    def _handle_family_handoff(
        self,
        ctx: SessionContext,
        bills: list[dict[str, Any]],
        card_emis: list[dict[str, Any]],
        loan_emis: list[dict[str, Any]],
        is_sample: bool,
    ) -> TurnResponse:
        summary = ""
        if ctx.pending_payment:
            p = ctx.pending_payment
            summary = (
                f"SpeakOut! Family Check: Please help verify and pay my {p.biller_name} "
                f"(ending {p.account_last4}, {p.amount_type.replace('_', ' ').title()}) "
                f"for Rs.{p.amount:,}, due on {p.due_date}."
            )
        elif ctx.active_entity_type == "bill" and ctx.active_entity_id:
            b = self.repo.get_bill_by_id(ctx.active_entity_id)
            if b:
                summary = (
                    f"SpeakOut! Family Check: Please help verify and pay my {b['biller_name']} "
                    f"(ending {b['account_last4']}) for Rs.{b['total_due']:,}, due on {b['due_date']}."
                )
        elif ctx.active_entity_type == "loan_emi" and ctx.active_entity_id:
            loan = self.repo.get_loan_emi_by_id(ctx.active_entity_id)
            if loan:
                summary = (
                    f"SpeakOut! Family Check: Please help review my {loan['item_name']} loan EMI "
                    f"with {loan['lender_name']} for Rs.{loan['monthly_amount']:,}/month "
                    f"({loan['remaining_months']} months left), due on {loan['due_date']}."
                )
        elif ctx.active_entity_type == "card_emi" and ctx.active_entity_id:
            for e in card_emis:
                if e["id"] == ctx.active_entity_id:
                    summary = (
                        f"SpeakOut! Family Check: Please help review my {e['merchant_name']} EMI "
                        f"(Rs.{e['monthly_amount']:,}/month inside {e['biller_name']} total Rs.{e['card_total_due']:,}), "
                        f"due on {e['due_date']}."
                    )
                    break

        if not summary:
            unpaid_bills = [b for b in bills if b.get("status", "UNPAID") != "PAID"]
            unpaid_loans = [l for l in loan_emis if l.get("status", "UNPAID") != "PAID"]
            total_due = sum(int(b["total_due"]) for b in unpaid_bills) + sum(
                int(l["monthly_amount"]) for l in unpaid_loans
            )
            if unpaid_bills:
                urgent = unpaid_bills[0]
                summary = (
                    f"SpeakOut! Family Check: Next due is {urgent['biller_name']} "
                    f"(ending {urgent['account_last4']}) for Rs.{urgent['total_due']:,} on {urgent['due_date']}. "
                    f"Total unpaid cycle due across {len(unpaid_bills)} bills and {len(unpaid_loans)} loan EMI is Rs.{total_due:,}."
                )
            else:
                summary = "SpeakOut! Family Check: All current bills are marked paid. No pending payments right now."

        wa_url = f"https://wa.me/?text={urllib.parse.quote(summary)}"
        ctx.state = "FAMILY_HANDOFF"
        ctx.last_whatsapp_url = wa_url
        ctx.last_whatsapp_summary = summary
        return self._reply(
            ctx,
            "ASK_FAMILY",
            "Ready to share with your family on WhatsApp. Tap Share on WhatsApp to send the exact bill details.",
            is_sample,
            whatsapp_url=wa_url,
            whatsapp_summary=summary,
        )

    def _handle_print_statement(self, ctx: SessionContext, parsed: Any, is_sample: bool) -> TurnResponse:
        statements = self.repo.get_statements()
        if not statements:
            return self._reply(
                ctx,
                "PRINT_STATEMENT",
                "No statement is loaded yet. Opening the statement upload picker so you can upload your PDF.",
                is_sample,
                open_file_picker=True,
            )

        matched = statements
        if parsed.biller_query:
            matched = [s for s in matched if parsed.biller_query in s["biller_name"].lower()]
        if parsed.month_query:
            period_matched = [s for s in matched if parsed.month_query.lower() in s["period_label"].lower()]
            if not period_matched:
                available = ", ".join(s["period_label"] for s in matched[:3]) or "none"
                return self._reply(
                    ctx,
                    "PRINT_STATEMENT",
                    f"I do not have a {parsed.month_query} statement loaded. Available statement period: {available}. You can upload your PDF below.",
                    is_sample,
                    open_file_picker=True,
                )
            matched = period_matched

        if not matched:
            return self._reply(
                ctx,
                "PRINT_STATEMENT",
                "No matching statement found. You can upload your bank PDF below.",
                is_sample,
                open_file_picker=True,
            )

        stmt = matched[0]
        ctx.state = "IDLE"
        ctx.last_statement_id = stmt["id"]
        spoken = (
            f"Your 22-point large-print PDF for {stmt['biller_name']} ({stmt['period_label']}) is ready. "
            f"Tap Download Large-Print PDF to print or share with a local print shop."
        )
        return self._reply(ctx, "PRINT_STATEMENT", spoken, is_sample, statement_id=stmt["id"])

    def _reply(
        self,
        ctx: SessionContext,
        intent: str,
        spoken_text: str,
        is_sample: bool,
        show_fallback_cards: bool = False,
        requires_confirm_twin: bool = False,
        confirm_token: str | None = None,
        confirm_expires_at: float | None = None,
        handoff: dict[str, Any] | None = None,
        whatsapp_url: str | None = None,
        whatsapp_summary: str | None = None,
        statement_id: int | None = None,
        open_file_picker: bool = False,
        preserve_ui: bool = False,
        switched_lang: str | None = None,
    ) -> TurnResponse:
        if intent != "REPEAT":
            ctx.last_spoken = spoken_text
        return TurnResponse(
            state=ctx.state,
            intent=intent,
            spoken_text=spoken_text,
            display_text=spoken_text,
            lang=ctx.lang,
            show_fallback_cards=show_fallback_cards,
            requires_confirm_twin=requires_confirm_twin,
            confirm_token=confirm_token,
            confirm_expires_at=confirm_expires_at,
            handoff=handoff,
            whatsapp_url=whatsapp_url,
            whatsapp_summary=whatsapp_summary,
            statement_id=statement_id,
            open_file_picker=open_file_picker,
            preserve_ui=preserve_ui,
            switched_lang=switched_lang,
            is_sample_data=is_sample,
        )