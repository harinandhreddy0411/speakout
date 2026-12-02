"""End-to-end check of a RUNNING SpeakOut server over real HTTP (cookies, headers, limits).

    python scripts/smoke_http.py http://localhost:8000

Uses only the standard library. Exit code 0 = every check passed.
"""

import http.cookiejar
import json
import sys
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
failures: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    print(("PASS  " if condition else "FAIL  ") + name + (f"  [{detail}]" if detail and not condition else ""))
    if not condition:
        failures.append(name)


class Visitor:
    """One browser: its own cookie jar."""

    def __init__(self) -> None:
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, method: str, path: str, body=None, raw: bytes | None = None, headers: dict | None = None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers or {})
        if body is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with self.opener.open(req, timeout=20) as resp:
                payload = resp.read()
                return resp.status, payload, resp.headers
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), exc.headers

    def json(self, method: str, path: str, body=None):
        status, payload, _ = self.request(method, path, body)
        try:
            return status, json.loads(payload)
        except ValueError:
            return status, {}


a, b = Visitor(), Visitor()

status, payload, headers = a.request("GET", "/")
check("main screen is served", status == 200 and b"SpeakOut" in payload)
check("a private session cookie is issued", "speakout_sid" in (headers.get("Set-Cookie") or ""))
check("cookie is HttpOnly", "httponly" in (headers.get("Set-Cookie") or "").lower())

status, health = a.json("GET", "/health")
check("health reports Asia/Kolkata", status == 200 and health.get("timezone") == "Asia/Kolkata")

status, ledger_a = a.json("GET", "/api/ledger")
status, ledger_b = b.json("GET", "/api/ledger")
bescom_a = next(x for x in ledger_a["bills"] if x["biller_key"] == "bescom")

# --- one visitor's actions must not change another visitor's view
status, turn = a.json("POST", "/api/voice/turn", {"session_id": "t1", "text": "Pay BESCOM bill", "lang": "en"})
check("payment waits for confirmation", turn.get("state") == "CONFIRMING_PAYMENT")
status, turn = a.json("POST", "/api/voice/turn", {"session_id": "t1", "text": "I do not confirm payment", "lang": "en"})
check("a negated sentence does not confirm", turn.get("state") == "IDLE" and not turn.get("handoff"))
a.json("POST", "/api/voice/turn", {"session_id": "t1", "text": "Pay BESCOM bill", "lang": "en"})
status, turn = a.json("POST", "/api/voice/turn", {"session_id": "t1", "text": "Confirm pay", "lang": "en"})
check("exact 'Confirm pay' opens the handoff", turn.get("state") == "PAYMENT_HANDOFF")
status, done = a.json("POST", "/api/payment/complete-demo", {"session_id": "t1", "entity_type": "bill", "entity_id": bescom_a["id"], "lang": "en"})
status, done2 = a.json("POST", "/api/payment/complete-demo", {"session_id": "t1", "entity_type": "bill", "entity_id": bescom_a["id"], "lang": "en"})
check("second 'mark paid' changes nothing", done2.get("already_paid") is True)
status, ledger_b2 = b.json("GET", "/api/ledger")
bescom_b = next(x for x in ledger_b2["bills"] if x["biller_key"] == "bescom")
check("another visitor still sees BESCOM unpaid", bescom_b["status"] == "UNPAID")

# --- statements are private
status, payload, headers = a.request("POST", "/api/pdf/load-sample-locked", raw=b"password=HARI4821&lang=en", headers={"Content-Type": "application/x-www-form-urlencoded"})
sid = json.loads(payload).get("statement_id") if status == 200 else None
check("sample statement loads", status == 200 and sid is not None, f"status {status}")
if sid:
    status, pdf, h = a.request("GET", f"/api/pdf/large-print/{sid}")
    check("owner can download the large-print PDF", status == 200 and pdf.startswith(b"%PDF"))
    status, _, _ = b.request("GET", f"/api/pdf/large-print/{sid}")
    check("another visitor cannot download it", status == 404, f"status {status}")

# --- input limits
status, _, _ = a.request("POST", "/api/voice/turn", raw=b"x" * (200 * 1024), headers={"Content-Type": "application/json"})
check("oversized JSON body is refused", status == 413, f"status {status}")

# --- reset
status, reset = a.json("POST", "/api/session/reset", {"lang": "en"})
bescom_reset = next(x for x in reset["ledger"]["bills"] if x["biller_key"] == "bescom")
check("reset restores the sample ledger", status == 200 and bescom_reset["status"] == "UNPAID" and len(reset["ledger"]["statements"]) == 1)

# --- the person's own cards, bills and EMIs
status, added = a.json("POST", "/api/bills", {"name": "ICICI Amazon Pay", "bill_type": "CREDIT_CARD", "last4": "5519", "total_due": "8940.50", "min_due": "895", "due_date": "2026-12-20"})
check("a card can be added with exact paise", status == 200 and any(b["total_due_paise"] == 894050 for b in added["ledger"]["bills"]))
status, _ = a.json("POST", "/api/bills", {"name": "X", "bill_type": "CREDIT_CARD", "last4": "12", "total_due": "-1", "due_date": "2026-12-20"})
check("an invalid card is refused", status == 422)
status, emi = a.json("POST", "/api/emis", {"kind": "loan", "lender": "Bajaj Finserv", "item": "Washing machine", "monthly": "2300.50", "total_months": 12, "paid_months": 4, "due_date": "2026-12-05"})
check("an EMI keeps its months paid and months left", status == 200 and any(l["remaining_months"] == 8 for l in emi["ledger"]["loan_emis"]))
status, _ = b.json("GET", "/api/ledger")
check("another visitor does not see them", status == 200 and not any(x["biller_name"] == "ICICI Amazon Pay" for x in _["bills"]))


print()
print("ALL CHECKS PASSED" if not failures else f"{len(failures)} CHECK(S) FAILED: {failures}")
sys.exit(1 if failures else 0)
