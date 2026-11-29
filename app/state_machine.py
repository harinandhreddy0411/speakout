import os
import re
import time
import urllib.parse
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from reportlab.graphics import renderSVG
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing

from app.db import LedgerRepository, ist_today, parse_iso_date
from app.i18n import join_alternatives, t
from app.intent_engine import IntentEngine, is_pure_anaphoric_pay
from app.money import format_inr, paise_to_display, spoken_amount, upi_amount
from app.normalizer import detect_script_language, format_spoken_date

CONFIRMATION_TTL_SECONDS = 180
PLACEHOLDER_VPA = "speakout.demo@upi"
PLACEHOLDER_LINK_PAISE = 100  # the placeholder link only ever carries Rs 1.00


def configured_demo_vpa() -> str:
    """Payee for the demo handoff.

    Set SPEAKOUT_DEMO_VPA to your OWN test UPI id to get a link that carries the real bill
    amount. Without it the link uses a placeholder payee and Rs 1.00, so scanning it can never
    send a real bill amount to a stranger.
    """

    return os.getenv("SPEAKOUT_DEMO_VPA", "").strip()


def window_days_overdue(due_iso: str, today: date) -> int:
    due = parse_iso_date(due_iso)
    return (today - due).days if due else 0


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
        end = date(year + (month == 12), (month % 12) + 1, 1) - timedelta(days=1)
        return start, end
    return None


def _when(iso: str) -> str:
    """Readable date for the WhatsApp text message ("2 Dec 2026")."""

    d = parse_iso_date(iso)
    return f"{d.day} {d.strftime('%b %Y')}" if d else str(iso)
MAX_CONTEXTS_PER_VISITOR = 16


def _rs(paise: int) -> str:
    """'Rs.14,820' style text for the WhatsApp message."""
    return format_inr(paise).replace("₹", "Rs.")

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
    amount_paise: int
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
        self.sessions: OrderedDict[str, SessionContext] = OrderedDict()

    def get_session(self, session_id: str) -> SessionContext:
        """Conversation state for one browser tab. Only the 16 most recent tabs are kept."""
        key = str(session_id)[:64]
        if key in self.sessions:
            self.sessions.move_to_end(key)
        else:
            self.sessions[key] = SessionContext()
            while len(self.sessions) > MAX_CONTEXTS_PER_VISITOR:
                self.sessions.popitem(last=False)
        return self.sessions[key]

    def invalidate_pending_for_entity(self, entity_type: str, entity_id: int) -> None:
        for ctx in self.sessions.values():
            if (
                ctx.pending_payment
                and ctx.pending_payment.entity_type == entity_type
                and ctx.pending_payment.entity_id == entity_id
            ):
                ctx.pending_payment = None
                ctx.state = "IDLE"

    def invalidate_pending_for_bill(self, bill_id: int) -> None:
        self.invalidate_pending_for_entity("bill", bill_id)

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
            return self._reply(ctx, "CANCEL", t(ctx.lang, "cancelled"), is_sample)

        if parsed.intent == "REPEAT":
            text = ctx.last_spoken or t(ctx.lang, "ready")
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
                t(ctx.lang, "invalid_confirm"),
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
                t(ctx.lang, "unknown_biller", name=parsed.unknown_biller),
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
                t(ctx.lang, "check_scam"),
                is_sample,
            )

        ctx.failed_voice_turns += 1
        show_cards = ctx.failed_voice_turns >= 2
        msg = t(ctx.lang, "no_intent_cards" if show_cards else "no_intent_first")
        return self._reply(ctx, "NO_INTENT", msg, is_sample, show_fallback_cards=show_cards)

    def confirm_payment_by_tap(self, session_id: str, token: str) -> TurnResponse:
        ctx = self.get_session(session_id)
        is_sample = self.repo.has_only_sample_data()
        if not ctx.pending_payment or ctx.pending_payment.idempotency_token != token:
            return self._reply(
                ctx,
                "CONFIRM_PAY",
                t(ctx.lang, "no_active_payment"),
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
            return self._reply(ctx, "QUERY_EMI", t(ctx.lang, "no_matching_emi"), is_sample)

        if len(matches) > 1:
            ctx.state = "DISAMBIGUATING"
            ctx.pending_candidates = matches
            ctx.active_entity_type = None
            ctx.active_entity_id = None
            names = [
                f"{idx + 1}: {m['data'].get('merchant_name') or m['data'].get('item_name')}"
                for idx, m in enumerate(matches)
            ]
            spoken = t(ctx.lang, "multi_emi", n=len(matches), names=", ".join(names))
            return self._reply(ctx, "QUERY_EMI", spoken, is_sample)

        return self._describe_single_emi(ctx, matches[0], is_sample)

    def _describe_single_emi(self, ctx: SessionContext, item: dict[str, Any], is_sample: bool) -> TurnResponse:
        ctx.state = "IDLE"
        ctx.pending_candidates = []
        ctx.failed_voice_turns = 0
        data = item["data"]
        due_text = format_spoken_date(data["due_date"], ctx.lang, ist_today())

        if item["kind"] == "card_emi":
            ctx.active_entity_type = "card_emi"
            ctx.active_entity_id = data["id"]
            amt = spoken_amount(data["monthly_amount_paise"], ctx.lang)
            if data["remaining_months"] is None:
                spoken = t(
                    ctx.lang, "emi_card_no_tenure",
                    item=data["merchant_name"], biller=data["biller_name"], amt=amt, due=due_text,
                )
            else:
                spoken = t(
                    ctx.lang, "emi_card",
                    item=data["merchant_name"], biller=data["biller_name"],
                    months=data["remaining_months"], amt=amt, due=due_text,
                )
            return self._reply(ctx, "QUERY_EMI", spoken, is_sample)

        ctx.active_entity_type = "loan_emi"
        ctx.active_entity_id = data["id"]
        amt = spoken_amount(data["monthly_amount_paise"], ctx.lang)
        spoken = t(
            ctx.lang, "emi_loan",
            item=data["item_name"], lender=data["lender_name"],
            months=data["remaining_months"], amt=amt, due=due_text,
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
                if self._has_token(parsed.item_query, c["data"].get("merchant_name") or c["data"].get("item_name") or "")
            ]
            # Never guess: an item word that fits two candidates is still ambiguous.
            if len(hits) == 1:
                chosen = hits[0]

        if not chosen:
            names = [c["data"].get("merchant_name") or c["data"].get("item_name") for c in candidates]
            return self._reply(
                ctx,
                "DISAMBIGUATE_CHOICE",
                t(ctx.lang, "disambig_again", names=join_alternatives(ctx.lang, names)),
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
            return self._reply(ctx, "QUERY_BILLS_DUE", t(lang, "window_past"), is_sample)

        unpaid = [b for b in bills if b.get("status", "UNPAID") != "PAID"]

        if parsed.biller_query:
            exact = [b for b in bills if b["biller_key"].lower() == parsed.biller_query]
            if exact and all(b.get("status") == "PAID" for b in exact):
                b = exact[0]
                return self._reply(
                    ctx,
                    "QUERY_BILLS_DUE",
                    t(lang, "bill_already_paid_period", biller=b["biller_name"], last4=b["account_last4"]),
                    is_sample,
                )
            unpaid = [b for b in unpaid if b["biller_key"].lower() == parsed.biller_query]

        def due_of(bill: dict[str, Any]) -> date | None:
            return parse_iso_date(bill["due_date"])  # None for an unreadable date: never crashes

        unpaid = sorted(unpaid, key=lambda b: due_of(b) or date.max)
        overdue = [b for b in unpaid if (d := due_of(b)) is not None and d < today]
        upcoming = [b for b in unpaid if (d := due_of(b)) is None or d >= today]

        rng = resolve_window(window, today)
        if rng is None:
            in_window = [] if window == "overdue" else upcoming
        else:
            in_window = [b for b in upcoming if (d := due_of(b)) is not None and rng[0] <= d <= rng[1]]

        # A late bill is the thing most worth hearing about, so it is announced for every
        # "right now" style question instead of silently disappearing from the list.
        surface_overdue = window in {None, "overdue", "today", "tomorrow", "this_week", "this_month"}
        show_overdue = overdue if surface_overdue else []
        items = show_overdue + in_window

        if not items:
            ctx.active_entity_type = None
            ctx.active_entity_id = None
            key = "no_overdue_bills" if window == "overdue" else "no_unpaid_bills"
            return self._reply(ctx, "QUERY_BILLS_DUE", t(lang, key), is_sample)

        overdue_ids = {b["id"] for b in show_overdue}

        def part(b: dict[str, Any]) -> str:
            amt = spoken_amount(b["total_due_paise"], lang)
            if b["id"] in overdue_ids:
                return t(lang, "bill_part_overdue", biller=b["biller_name"], amt=amt, days=window_days_overdue(b["due_date"], today))
            return t(lang, "bill_part", biller=b["biller_name"], amt=amt, due=format_spoken_date(b["due_date"], lang, today))

        if len(items) == 1:
            b = items[0]
            ctx.active_entity_type = "bill"
            ctx.active_entity_id = b["id"]
            amt = spoken_amount(b["total_due_paise"], lang)
            due = format_spoken_date(b["due_date"], lang, today)
            if b["id"] in overdue_ids:
                spoken = t(
                    lang, "one_bill_overdue",
                    biller=b["biller_name"], last4=b["account_last4"],
                    days=window_days_overdue(b["due_date"], today), amt=amt, due=due,
                )
            else:
                spoken = t(lang, "one_bill_due", biller=b["biller_name"], last4=b["account_last4"], amt=amt, due=due)
            return self._reply(ctx, "QUERY_BILLS_DUE", spoken, is_sample)

        ctx.active_entity_type = None
        ctx.active_entity_id = None
        parts = "; ".join(part(b) for b in items)
        if show_overdue and not in_window and window != "overdue":
            spoken = t(lang, "overdue_only", parts=parts)
        else:
            spoken = t(lang, "many_bills_due", n=len(items), parts=parts)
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
                        spoken = t(
                            ctx.lang, "card_emi_pay",
                            item=e["merchant_name"], biller=parent["biller_name"],
                            tot=spoken_amount(parent["total_due_paise"], ctx.lang),
                            mn=spoken_amount(parent["min_due_paise"], ctx.lang),
                        )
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
                            spoken = t(
                                ctx.lang, "card_emi_pay_anaphoric",
                                item=e["merchant_name"], biller=parent["biller_name"],
                                tot=spoken_amount(parent["total_due_paise"], ctx.lang),
                                mn=spoken_amount(parent["min_due_paise"], ctx.lang),
                            )
                            return self._reply(ctx, "INITIATE_PAY", spoken, is_sample)

        if target_bill:
            if target_bill.get("status") == "PAID":
                return self._reply(
                    ctx,
                    "INITIATE_PAY",
                    t(ctx.lang, "already_paid_bill", biller=target_bill["biller_name"]),
                    is_sample,
                )
            if target_bill["bill_type"] == "CREDIT_CARD" and target_bill["total_due_paise"] != target_bill["min_due_paise"]:
                ctx.state = "SELECTING_PAY_AMOUNT"
                ctx.pending_bill_for_amount = target_bill
                spoken = t(
                    ctx.lang, "pay_amount_prompt",
                    biller=target_bill["biller_name"], last4=target_bill["account_last4"],
                    tot=spoken_amount(target_bill["total_due_paise"], ctx.lang),
                    mn=spoken_amount(target_bill["min_due_paise"], ctx.lang),
                )
                return self._reply(ctx, "INITIATE_PAY", spoken, is_sample)
            return self._enter_confirm_payment(
                ctx,
                entity_type="bill",
                entity_id=target_bill["id"],
                entity_version=target_bill["version"],
                biller_name=target_bill["biller_name"],
                account_last4=target_bill["account_last4"],
                amount_paise=target_bill["total_due_paise"],
                amount_type="TOTAL",
                due_date=target_bill["due_date"],
                is_sample=is_sample,
            )

        if target_loan:
            if target_loan.get("status") == "PAID":
                return self._reply(
                    ctx,
                    "INITIATE_PAY",
                    t(ctx.lang, "already_paid_loan", lender=target_loan["lender_name"], item=target_loan["item_name"]),
                    is_sample,
                )
            return self._enter_confirm_payment(
                ctx,
                entity_type="loan_emi",
                entity_id=target_loan["id"],
                entity_version=target_loan["version"],
                biller_name=f"{target_loan['lender_name']} ({target_loan['item_name']})",
                account_last4="LOAN",
                amount_paise=target_loan["monthly_amount_paise"],
                amount_type="EMI_INSTALMENT",
                due_date=target_loan["due_date"],
                is_sample=is_sample,
            )

        return self._reply(
            ctx,
            "INITIATE_PAY",
            t(ctx.lang, "which_bill_pay"),
            is_sample,
        )

    def _handle_select_pay_amount(self, ctx: SessionContext, amount_type: str, is_sample: bool) -> TurnResponse:
        bill = ctx.pending_bill_for_amount
        if not bill:
            ctx.state = "IDLE"
            return self._reply(ctx, "SELECT_PAY_AMOUNT", t(ctx.lang, "say_bill_first"), is_sample)

        live_bill = self.repo.get_bill_by_id(bill["id"])
        if not live_bill:
            ctx.state = "IDLE"
            return self._reply(ctx, "SELECT_PAY_AMOUNT", t(ctx.lang, "bill_unavailable"), is_sample)

        amount_paise = live_bill["min_due_paise"] if amount_type == "MINIMUM" else live_bill["total_due_paise"]
        ctx.pending_bill_for_amount = None
        return self._enter_confirm_payment(
            ctx,
            entity_type="bill",
            entity_id=live_bill["id"],
            entity_version=live_bill["version"],
            biller_name=live_bill["biller_name"],
            account_last4=live_bill["account_last4"],
            amount_paise=amount_paise,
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
        amount_paise: int,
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
            amount_paise=amount_paise,
            amount_type=amount_type,
            due_date=due_date,
            created_at_epoch=now_epoch,
            idempotency_token=token,
        )
        spoken = t(
            ctx.lang, "confirm_prompt",
            atype=t(ctx.lang, f"amount_type_{amount_type}"),
            amt=spoken_amount(amount_paise, ctx.lang), biller=biller_name,
            due=format_spoken_date(due_date, ctx.lang, ist_today()),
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
                t(ctx.lang, "handoff_already_open"),
                is_sample,
                handoff=pending.handoff_payload,
            )

        if ctx.state != "CONFIRMING_PAYMENT" or not pending:
            return self._reply(
                ctx,
                "CONFIRM_PAY",
                t(ctx.lang, "no_payment_waiting"),
                is_sample,
            )

        if (time.time() - pending.created_at_epoch) > CONFIRMATION_TTL_SECONDS:
            ctx.state = "IDLE"
            ctx.pending_payment = None
            return self._reply(
                ctx,
                "CONFIRM_PAY",
                t(ctx.lang, "confirmation_expired"),
                is_sample,
            )

        # Bills AND loan instalments: if the record changed while the person was confirming
        # (new PDF, new fetch, marked paid), the confirmation is void.
        live_version = self.repo.get_entity_version(pending.entity_type, pending.entity_id)
        if live_version is None or live_version != pending.entity_version:
            ctx.state = "IDLE"
            ctx.pending_payment = None
            return self._reply(ctx, "CONFIRM_PAY", t(ctx.lang, "bill_updated"), is_sample)

        custom_vpa = configured_demo_vpa()
        payee_vpa = custom_vpa or PLACEHOLDER_VPA
        link_paise = pending.amount_paise if custom_vpa else PLACEHOLDER_LINK_PAISE
        note = urllib.parse.quote(f"SpeakOut Demo {pending.biller_name}")
        upi_uri = (
            f"upi://pay?pa={urllib.parse.quote(payee_vpa, safe='@.-_')}&pn=SpeakOut%20Demo%20Test"
            f"&am={upi_amount(link_paise)}&cu=INR&tn={note}&tr={pending.idempotency_token.replace('-', '')[:24]}"
        )
        record = self.repo.record_payment_handoff(
            idempotency_token=pending.idempotency_token,
            entity_type=pending.entity_type,
            entity_id=pending.entity_id,
            biller_name=pending.biller_name,
            amount_paise=pending.amount_paise,
            amount_type=pending.amount_type,
            upi_uri=upi_uri,
        )

        if custom_vpa:
            mode_notice = (
                "TEST handoff: the payee is the test UPI ID set by this app's host, not the biller. "
                "A production version would route through Bharat Connect (BBPS)."
            )
        else:
            mode_notice = (
                f"DEMO handoff: this link pays only {format_inr(PLACEHOLDER_LINK_PAISE)} to a placeholder test ID, "
                f"not the biller. The real bill amount of {format_inr(pending.amount_paise)} is what a production "
                "version would pay through Bharat Connect (BBPS)."
            )

        handoff_payload = {
            "idempotency_token": record["idempotency_token"],
            "entity_type": pending.entity_type,
            "entity_id": pending.entity_id,
            "biller_name": pending.biller_name,
            "account_last4": pending.account_last4,
            "amount": paise_to_display(pending.amount_paise),
            "amount_paise": pending.amount_paise,
            "amount_type": pending.amount_type,
            "link_amount_paise": link_paise,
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

        spoken = t(
            ctx.lang, "confirmed_handoff",
            biller=pending.biller_name, amt=spoken_amount(pending.amount_paise, ctx.lang),
        )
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
                f"for {_rs(p.amount_paise)}, due on {_when(p.due_date)}."
            )
        elif ctx.active_entity_type == "bill" and ctx.active_entity_id:
            b = self.repo.get_bill_by_id(ctx.active_entity_id)
            if b:
                summary = (
                    f"SpeakOut! Family Check: Please help verify and pay my {b['biller_name']} "
                    f"(ending {b['account_last4']}) for {_rs(b['total_due_paise'])}, due on {_when(b['due_date'])}."
                )
        elif ctx.active_entity_type == "loan_emi" and ctx.active_entity_id:
            loan = self.repo.get_loan_emi_by_id(ctx.active_entity_id)
            if loan:
                summary = (
                    f"SpeakOut! Family Check: Please help review my {loan['item_name']} loan EMI "
                    f"with {loan['lender_name']} for {_rs(loan['monthly_amount_paise'])}/month "
                    f"({loan['remaining_months']} months left), due on {_when(loan['due_date'])}."
                )
        elif ctx.active_entity_type == "card_emi" and ctx.active_entity_id:
            for e in card_emis:
                if e["id"] == ctx.active_entity_id:
                    summary = (
                        f"SpeakOut! Family Check: Please help review my {e['merchant_name']} EMI "
                        f"({_rs(e['monthly_amount_paise'])}/month inside {e['biller_name']} total {_rs(e['card_total_due_paise'])}), "
                        f"due on {_when(e['due_date'])}."
                    )
                    break

        if not summary:
            unpaid_bills = [b for b in bills if b.get("status", "UNPAID") != "PAID"]
            unpaid_loans = [l for l in loan_emis if l.get("status", "UNPAID") != "PAID"]
            total_due_paise = sum(int(b["total_due_paise"]) for b in unpaid_bills) + sum(
                int(l["monthly_amount_paise"]) for l in unpaid_loans
            )
            if unpaid_bills:
                urgent = unpaid_bills[0]
                summary = (
                    f"SpeakOut! Family Check: Next due is {urgent['biller_name']} "
                    f"(ending {urgent['account_last4']}) for {_rs(urgent['total_due_paise'])} on {_when(urgent['due_date'])}. "
                    f"Total unpaid cycle due across {len(unpaid_bills)} bills and {len(unpaid_loans)} loan EMI is {_rs(total_due_paise)}."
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
            t(ctx.lang, "family_ready"),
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
                t(ctx.lang, "no_statement_loaded"),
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
                    t(ctx.lang, "no_month_statement", month=parsed.month_query, available=available),
                    is_sample,
                    open_file_picker=True,
                )
            matched = period_matched

        if not matched:
            return self._reply(
                ctx,
                "PRINT_STATEMENT",
                t(ctx.lang, "no_matching_statement"),
                is_sample,
                open_file_picker=True,
            )

        stmt = matched[0]
        ctx.state = "IDLE"
        ctx.last_statement_id = stmt["id"]
        spoken = t(ctx.lang, "statement_ready", biller=stmt["biller_name"], period=stmt["period_label"])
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