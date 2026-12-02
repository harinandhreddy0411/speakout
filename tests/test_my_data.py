"""Adding, editing and deleting the person's own cards, bills and EMIs."""

import pytest


def _ledger(client):
    return client.get("/api/ledger").json()


def test_add_a_credit_card_with_exact_amounts_and_ask_about_it_by_voice(api_env):
    repo, fsm, client = api_env
    r = client.post("/api/bills", json={"name": "ICICI Amazon Pay Card", "bill_type": "CREDIT_CARD", "last4": "5519",
                                        "total_due": "8940.50", "min_due": "895", "due_date": "2026-12-20"})
    assert r.status_code == 200, r.text
    card = [b for b in r.json()["ledger"]["bills"] if b["biller_name"] == "ICICI Amazon Pay Card"][0]
    assert card["total_due_paise"] == 894050 and card["min_due_paise"] == 89500 and card["biller_key"] == "icici"
    assert "icici" in fsm.handle_turn("v", "what is my ICICI bill", "en").spoken_text.lower()


def test_utility_bill_minimum_equals_total(api_env):
    _, _, client = api_env
    client.post("/api/bills", json={"name": "Tata Power", "bill_type": "UTILITY", "last4": "1234", "total_due": "2100", "due_date": "2026-12-10"})
    bill = [b for b in _ledger(client)["bills"] if b["biller_name"] == "Tata Power"][0]
    assert bill["min_due_paise"] == bill["total_due_paise"] == 210000


@pytest.mark.parametrize(
    "body",
    [
        {"name": "X", "bill_type": "CREDIT_CARD", "last4": "1234", "total_due": "100", "due_date": "2026-12-10"},
        {"name": "Card", "bill_type": "CREDIT_CARD", "last4": "12", "total_due": "100", "due_date": "2026-12-10"},
        {"name": "Card", "bill_type": "CREDIT_CARD", "last4": "1234", "total_due": "-5", "due_date": "2026-12-10"},
        {"name": "Card", "bill_type": "CREDIT_CARD", "last4": "1234", "total_due": "100.555", "due_date": "2026-12-10"},
        {"name": "Card", "bill_type": "CREDIT_CARD", "last4": "1234", "total_due": "100", "min_due": "500", "due_date": "2026-12-10"},
        {"name": "Card", "bill_type": "CREDIT_CARD", "last4": "1234", "total_due": "100", "due_date": "2026-13-45"},
    ],
)
def test_bad_bill_input_is_refused(api_env, body):
    _, _, client = api_env
    assert client.post("/api/bills", json=body).status_code == 422


def test_add_card_emi_with_months_paid_and_remaining(api_env):
    _, fsm, client = api_env
    hdfc = [b for b in _ledger(client)["bills"] if b["biller_key"] == "hdfc"][0]
    r = client.post("/api/emis", json={"kind": "card", "card_bill_id": hdfc["id"], "item": "Sony Soundbar", "monthly": "1850",
                                        "total_months": 9, "paid_months": 2, "due_date": "2026-12-12"})
    assert r.status_code == 200, r.text
    emi = [e for e in r.json()["ledger"]["card_emis"] if e["merchant_name"] == "Sony Soundbar"][0]
    assert (emi["total_months"], emi["paid_months"], emi["remaining_months"]) == (9, 2, 7)
    assert "7" in fsm.handle_turn("e", "how many months left on my soundbar EMI", "en").spoken_text


def test_add_loan_emi_and_validation(api_env):
    _, _, client = api_env
    ok = client.post("/api/emis", json={"kind": "loan", "lender": "Bajaj Finserv", "item": "Washing machine", "monthly": "2300.50",
                                         "total_months": 12, "paid_months": 4, "due_date": "2026-12-05"})
    assert ok.status_code == 200
    loan = [l for l in ok.json()["ledger"]["loan_emis"] if l["item_name"] == "Washing machine"][0]
    assert loan["monthly_amount_paise"] == 230050 and loan["remaining_months"] == 8
    for bad in (
        {"kind": "loan", "lender": "Bajaj", "item": "TV", "monthly": "100", "total_months": 6, "paid_months": 6, "due_date": "2026-12-05"},
        {"kind": "loan", "lender": "", "item": "TV", "monthly": "100", "total_months": 6, "paid_months": 1, "due_date": "2026-12-05"},
        {"kind": "card", "item": "TV", "monthly": "100", "total_months": 6, "paid_months": 1, "due_date": "2026-12-05"},
    ):
        assert client.post("/api/emis", json=bad).status_code == 422


def test_an_emi_cannot_be_attached_to_a_utility_bill(api_env):
    _, _, client = api_env
    bescom = [b for b in _ledger(client)["bills"] if b["biller_key"] == "bescom"][0]
    r = client.post("/api/emis", json={"kind": "card", "card_bill_id": bescom["id"], "item": "Fan", "monthly": "500",
                                        "total_months": 6, "paid_months": 1, "due_date": "2026-12-05"})
    assert r.status_code == 422


def test_edit_resets_a_paid_bill_to_unpaid_and_cancels_a_waiting_payment(api_env):
    _, fsm, client = api_env
    bescom = [b for b in _ledger(client)["bills"] if b["biller_key"] == "bescom"][0]
    assert fsm.handle_turn("p", "pay bescom", "en").state == "CONFIRMING_PAYMENT"
    r = client.put(f"/api/bills/{bescom['id']}", json={"name": "BESCOM Electricity", "bill_type": "UTILITY", "last4": "7734",
                                                        "total_due": "2500.25", "due_date": "2027-01-05"})
    assert r.status_code == 200
    assert fsm.handle_turn("p", "confirm pay", "en").handoff is None  # the waiting payment was for the old amount
    updated = [b for b in r.json()["ledger"]["bills"] if b["id"] == bescom["id"]][0]
    assert updated["total_due_paise"] == 250025 and updated["status"] == "UNPAID"


def test_delete_a_card_removes_its_emis_and_a_loan(api_env):
    _, _, client = api_env
    led = _ledger(client)
    hdfc = [b for b in led["bills"] if b["biller_key"] == "hdfc"][0]
    after = client.delete(f"/api/bills/{hdfc['id']}").json()["ledger"]
    assert all(b["id"] != hdfc["id"] for b in after["bills"])
    assert all(e["card_bill_id"] != hdfc["id"] for e in after["card_emis"])
    loan = after["loan_emis"][0]
    assert client.delete(f"/api/emis/loan/{loan['id']}").status_code == 200
    assert client.delete(f"/api/emis/loan/{loan['id']}").status_code == 404


def test_edit_a_loan_emi(api_env):
    _, _, client = api_env
    loan = _ledger(client)["loan_emis"][0]
    r = client.put(f"/api/emis/loan/{loan['id']}", json={"kind": "loan", "lender": loan["lender_name"], "item": loan["item_name"],
                                                          "monthly": "999.99", "total_months": 10, "paid_months": 3, "due_date": "2026-12-30"})
    assert r.status_code == 200
    row = [l for l in r.json()["ledger"]["loan_emis"] if l["id"] == loan["id"]][0]
    assert row["monthly_amount_paise"] == 99999 and row["remaining_months"] == 7


def test_two_cards_from_the_same_bank_get_distinct_voice_keys(api_env):
    _, _, client = api_env
    keys = []
    for name in ("HDFC Regalia", "HDFC Swiggy"):
        r = client.post("/api/bills", json={"name": name, "bill_type": "CREDIT_CARD", "last4": "9999", "total_due": "500", "due_date": "2026-12-10"})
        assert r.status_code == 200
    keys = {b["biller_key"] for b in _ledger(client)["bills"]}
    assert len(keys) == len(_ledger(client)["bills"])
