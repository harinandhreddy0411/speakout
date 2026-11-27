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
from app.normalizer import amount_to_spoken_words, detect_script_language

CONFIRMATION_TTL_SECONDS = 180
DEMO_TEST_VPA = "speakout.demo@upi"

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
            return self._reply(ctx, "CANCEL", "Cancelled. You are back on the main screen.", is_sample)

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
                "I did not hear an exact confirmation. Please say 'Confirm pay' or tap the Confirm Payment button, or say 'Cancel'.",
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
                f"I could not find any bill or EMI for {parsed.unknown_biller} in your ledger.",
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
        msg = (
            "I did not catch a bill or EMI question. Tap one of your bills on the screen or ask again."
            if show_cards
            else "I did not catch a bill or EMI question. Please tap and ask about your bills, EMIs, or statements."
        )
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
            if parsed.item_query and parsed.item_query in name_l:
                matches.append({"kind": "card_emi", "data": e})
            elif parsed.biller_query and parsed.biller_query == biller_l and not parsed.item_query:
                matches.append({"kind": "card_emi", "data": e})

        for l in loan_emis:
            name_l = f"{l['lender_name']} {l['item_name']}".lower()
            if parsed.item_query and parsed.item_query in name_l:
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
            return self._reply(ctx, "QUERY_EMI", "I could not find a matching EMI in your ledger.", is_sample)

        if len(matches) > 1:
            ctx.state = "DISAMBIGUATING"
            ctx.pending_candidates = matches
            ctx.active_entity_type = None
            ctx.active_entity_id = None
            names = [
                f"{idx + 1}: {m['data'].get('merchant_name') or m['data'].get('item_name')}"
                for idx, m in enumerate(matches)
            ]
            spoken = f"You have {len(matches)} matching EMIs: {', '.join(names)}. Which one do you mean?"
            return self._reply(ctx, "QUERY_EMI", spoken, is_sample)

        return self._describe_single_emi(ctx, matches[0], is_sample)

    def _describe_single_emi(self, ctx: SessionContext, item: dict[str, Any], is_sample: bool) -> TurnResponse:
        ctx.state = "IDLE"
        ctx.pending_candidates = []
        ctx.failed_voice_turns = 0
        data = item["data"]

        if item["kind"] == "card_emi":
            ctx.active_entity_type = "card_emi"
            ctx.active_entity_id = data["id"]
            amt = amount_to_spoken_words(data["monthly_amount"], ctx.lang)
            if data["remaining_months"] is None:
                spoken = (
                    f"Your {data['merchant_name']} EMI on {data['biller_name']} is {amt} per month, "
                    f"due on {data['due_date']}. Remaining tenure months are not listed in this statement."
                )
            else:
                spoken = (
                    f"Your {data['merchant_name']} EMI on {data['biller_name']} has {data['remaining_months']} months left "
                    f"at {amt} per month. It is billed inside your card statement due on {data['due_date']}."
                )
            return self._reply(ctx, "QUERY_EMI", spoken, is_sample)

        ctx.active_entity_type = "loan_emi"
        ctx.active_entity_id = data["id"]
        amt = amount_to_spoken_words(data["monthly_amount"], ctx.lang)
        spoken = (
            f"Your {data['item_name']} with {data['lender_name']} has {data['remaining_months']} months left "
            f"at {amt} per month. Next instalment is due on {data['due_date']}."
        )
        return self._reply(ctx, "QUERY_EMI", spoken, is_sample)

    def _handle_disambiguation_choice(self, ctx: SessionContext, parsed: Any, is_sample: bool) -> TurnResponse:
        candidates = ctx.pending_candidates
        chosen = None

        if parsed.choice_index is not None and 0 <= parsed.choice_index < len(candidates):
            chosen = candidates[parsed.choice_index]
        elif parsed.item_query:
            for c in candidates:
                label = (c["data"].get("merchant_name") or c["data"].get("item_name") or "").lower()
                if parsed.item_query in label:
                    chosen = c
                    break

        if not chosen:
            names = [c["data"].get("merchant_name") or c["data"].get("item_name") for c in candidates]
            return self._reply(
                ctx,
                "DISAMBIGUATE_CHOICE",
                f"I still need to know which one: {' or '.join(names)}. Say the item name or say first or second.",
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
        unpaid_bills = [b for b in bills if b.get("status", "UNPAID") != "PAID"]
        filtered = unpaid_bills

        if parsed.biller_query:
            exact = [b for b in bills if b["biller_key"].lower() == parsed.biller_query]
            if exact and all(b.get("status") == "PAID" for b in exact):
                b = exact[0]
                ctx.state = "IDLE"
                return self._reply(
                    ctx,
                    "QUERY_BILLS_DUE",
                    f"Your {b['biller_name']} ending {b['account_last4']} is already marked as paid for this cycle.",
                    is_sample,
                )
            filtered = [b for b in unpaid_bills if b["biller_key"].lower() == parsed.biller_query]

        if parsed.time_window == "today":
            filtered = [b for b in filtered if date.fromisoformat(b["due_date"]) == today]
        elif parsed.time_window == "tomorrow":
            filtered = [b for b in filtered if date.fromisoformat(b["due_date"]) == today + timedelta(days=1)]
        elif parsed.time_window == "this_week":
            week_end = today + timedelta(days=7)
            filtered = [b for b in filtered if today <= date.fromisoformat(b["due_date"]) <= week_end]
        elif parsed.time_window == "next_month":
            next_m = 1 if today.month == 12 else today.month + 1
            filtered = [b for b in filtered if date.fromisoformat(b["due_date"]).month == next_m]

        ctx.state = "IDLE"
        ctx.failed_voice_turns = 0

        if not filtered:
            ctx.active_entity_type = None
            ctx.active_entity_id = None
            return self._reply(ctx, "QUERY_BILLS_DUE", "You have no unpaid bills due in that period.", is_sample)

        if len(filtered) == 1:
            b = filtered[0]
            ctx.active_entity_type = "bill"
            ctx.active_entity_id = b["id"]
            amt = amount_to_spoken_words(b["total_due"], ctx.lang)
            spoken = (
                f"Your {b['biller_name']} ending {b['account_last4']} has a total due of {amt}, "
                f"due on {b['due_date']}. Say 'Pay it' to start payment or 'Ask my son' to share."
            )
            return self._reply(ctx, "QUERY_BILLS_DUE", spoken, is_sample)

        ctx.active_entity_type = None
        ctx.active_entity_id = None
        parts = [
            f"{b['biller_name']} for {amount_to_spoken_words(b['total_due'], ctx.lang)} due {b['due_date']}"
            for b in filtered
        ]
        spoken = f"You have {len(filtered)} bills due: " + "; ".join(parts) + ". Say which bill name you want to pay."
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
                if parsed.item_query in e["merchant_name"].lower():
                    parent = self.repo.get_bill_by_id(e["card_bill_id"])
                    if parent:
                        ctx.state = "SELECTING_PAY_AMOUNT"
                        ctx.pending_bill_for_amount = parent
                        tot = amount_to_spoken_words(parent["total_due"], ctx.lang)
                        mn = amount_to_spoken_words(parent["min_due"], ctx.lang)
                        spoken = (
                            f"{e['merchant_name']} is a card EMI billed inside your {parent['biller_name']} statement, "
                            f"not a separate payment. Do you want to pay the Total Due of {tot} or Minimum Due of {mn}?"
                        )
                        return self._reply(ctx, "INITIATE_PAY", spoken, is_sample)
            for l in loan_emis:
                if parsed.item_query in l["item_name"].lower():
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
                            spoken = (
                                f"{e['merchant_name']} is billed inside your {parent['biller_name']} bill. "
                                f"Do you want to pay the Total Due of {tot} or Minimum Due of {mn}?"
                            )
                            return self._reply(ctx, "INITIATE_PAY", spoken, is_sample)

        if target_bill:
            if target_bill.get("status") == "PAID":
                return self._reply(
                    ctx,
                    "INITIATE_PAY",
                    f"{target_bill['biller_name']} is already marked as paid for this cycle.",
                    is_sample,
                )
            if target_bill["bill_type"] == "CREDIT_CARD" and target_bill["total_due"] != target_bill["min_due"]:
                ctx.state = "SELECTING_PAY_AMOUNT"
                ctx.pending_bill_for_amount = target_bill
                tot = amount_to_spoken_words(target_bill["total_due"], ctx.lang)
                mn = amount_to_spoken_words(target_bill["min_due"], ctx.lang)
                spoken = (
                    f"For {target_bill['biller_name']} ending {target_bill['account_last4']}, "
                    f"do you want to pay the Total Due of {tot} or Minimum Due of {mn}?"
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
            "Which bill would you like to pay? Please say the biller or item name like HDFC, SBI, BESCOM, TV, Fridge, or Bajaj.",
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
        spoken = (
            f"Please confirm: {amount_type.lower().replace('_', ' ')} payment of {amt_spoken} "
            f"to {biller_name} due on {due_date}. Say 'Confirm pay', tap Confirm Payment, "
            f"say 'Ask my son', or say 'Cancel'."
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
                "There is no payment waiting for confirmation. Ask about a bill and say Pay first.",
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

        note = urllib.parse.quote(f"SpeakOut Demo {pending.biller_name}")
        upi_uri = (
            f"upi://pay?pa={DEMO_TEST_VPA}&pn=SpeakOut%20Demo%20Test"
            f"&am={pending.amount}&cu=INR&tn={note}"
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

        handoff_payload = {
            "idempotency_token": record["idempotency_token"],
            "entity_type": pending.entity_type,
            "entity_id": pending.entity_id,
            "biller_name": pending.biller_name,
            "account_last4": pending.account_last4,
            "amount": pending.amount,
            "amount_type": pending.amount_type,
            "payee_vpa": DEMO_TEST_VPA,
            "upi_uri": upi_uri,
            "upi_qr_svg": build_upi_qr_svg(upi_uri),
            "mode_notice": "Scan this UPI QR on your phone, or tap Open UPI App on mobile. Production routes through Bharat Connect (BBPS).",
            "ios_notice": "Enter your UPI PIN only inside your trusted UPI app.",
        }
        pending.confirmed = True
        pending.handoff_payload = handoff_payload
        ctx.state = "PAYMENT_HANDOFF"

        amt_spoken = amount_to_spoken_words(pending.amount, ctx.lang)
        spoken = (
            f"Confirmed. Payment QR and UPI handoff ready for {pending.biller_name}, {amt_spoken}. "
            f"Scan the QR code with your UPI app or tap Open UPI App on mobile."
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