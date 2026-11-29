import json
import os
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Any, Iterator
from zoneinfo import ZoneInfo

from .money import paise_to_display

IST = ZoneInfo("Asia/Kolkata")


def ist_now() -> datetime:
    return datetime.now(IST)


def ist_today() -> date:
    return ist_now().date()


def parse_iso_date(value: Any) -> date | None:
    """Return a real calendar date for 'YYYY-MM-DD' text, or None if it is not one."""
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def require_iso_date(value: Any, label: str = "date") -> str:
    parsed = parse_iso_date(value)
    if parsed is None:
        raise ValueError(f"{label} '{value}' is not a valid calendar date (expected YYYY-MM-DD).")
    return parsed.isoformat()


def _decorate_bill(row: dict[str, Any]) -> dict[str, Any]:
    row["total_due"] = paise_to_display(row["total_due_paise"])
    row["min_due"] = paise_to_display(row["min_due_paise"])
    return row


def _decorate_card_emi(row: dict[str, Any]) -> dict[str, Any]:
    row["monthly_amount"] = paise_to_display(row["monthly_amount_paise"])
    row["card_total_due"] = paise_to_display(row["card_total_due_paise"])
    row["card_min_due"] = paise_to_display(row["card_min_due_paise"])
    return row


def _decorate_loan(row: dict[str, Any]) -> dict[str, Any]:
    row["monthly_amount"] = paise_to_display(row["monthly_amount_paise"])
    return row


def _decorate_statement(row: dict[str, Any]) -> dict[str, Any]:
    row["transactions"] = [
        {**t, "amount": paise_to_display(int(t.get("amount_paise", 0)))}
        for t in json.loads(row.pop("transactions_json"))
    ]
    row["total_due"] = paise_to_display(row["total_due_paise"])
    row["min_due"] = paise_to_display(row["min_due_paise"])
    return row



class RealBillProtectedError(Exception):
    """Raised when a simulated bill would overwrite a bill that came from an uploaded statement."""

    def __init__(self, biller_key: str) -> None:
        super().__init__(biller_key)
        self.biller_key = biller_key

class LedgerRepository:
    """One visitor's private ledger, stored in its own SQLite file.

    Money is stored as integer paise in `*_paise` columns. Every returned row also carries the
    rupee value for display under the old field names (`total_due`, `min_due`, ...).
    """

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or os.path.join(tempfile.gettempdir(), "speakout", "ledger.db")
        parent = os.path.dirname(self.db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._init_schema()
        self._seed_if_empty()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def destroy(self) -> None:
        """Delete this ledger's files from disk."""
        for suffix in ("", "-wal", "-shm", "-journal"):
            try:
                os.remove(self.db_path + suffix)
            except FileNotFoundError:
                pass

    def reset(self) -> None:
        """Wipe everything and re-seed the demo data."""
        self.destroy()
        self._init_schema()
        self._seed_if_empty()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS bills (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    biller_name TEXT NOT NULL,
                    biller_key TEXT NOT NULL UNIQUE,
                    bill_type TEXT NOT NULL CHECK(bill_type IN ('CREDIT_CARD', 'UTILITY')),
                    account_last4 TEXT NOT NULL,
                    total_due_paise INTEGER NOT NULL,
                    min_due_paise INTEGER NOT NULL,
                    due_date TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'UNPAID',
                    version INTEGER NOT NULL DEFAULT 1,
                    is_sample INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS card_emis (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    card_bill_id INTEGER NOT NULL REFERENCES bills(id) ON DELETE CASCADE,
                    merchant_name TEXT NOT NULL,
                    monthly_amount_paise INTEGER NOT NULL,
                    total_months INTEGER,
                    paid_months INTEGER,
                    remaining_months INTEGER,
                    due_date TEXT NOT NULL,
                    is_sample INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS loan_emis (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lender_name TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    monthly_amount_paise INTEGER NOT NULL,
                    total_months INTEGER NOT NULL,
                    paid_months INTEGER NOT NULL,
                    remaining_months INTEGER NOT NULL,
                    due_date TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'UNPAID',
                    version INTEGER NOT NULL DEFAULT 1,
                    is_sample INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS statements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    biller_name TEXT NOT NULL,
                    account_last4 TEXT NOT NULL,
                    period_label TEXT NOT NULL,
                    total_due_paise INTEGER NOT NULL,
                    min_due_paise INTEGER NOT NULL,
                    due_date TEXT NOT NULL,
                    emi_tenure_available INTEGER NOT NULL DEFAULT 1,
                    transactions_json TEXT NOT NULL,
                    is_sample INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS payment_handoffs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    idempotency_token TEXT NOT NULL UNIQUE,
                    entity_type TEXT NOT NULL,
                    entity_id INTEGER NOT NULL,
                    biller_name TEXT NOT NULL,
                    amount_paise INTEGER NOT NULL,
                    amount_type TEXT NOT NULL,
                    upi_uri TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_if_empty(self) -> None:
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM bills").fetchone()[0]
            if count > 0:
                return

            today = ist_today()
            hdfc_due = (today + timedelta(days=2)).isoformat()
            sbi_due = (today + timedelta(days=5)).isoformat()
            bescom_due = (today + timedelta(days=4)).isoformat()
            bajaj_due = (today + timedelta(days=6)).isoformat()

            bill_sql = """
                INSERT INTO bills (biller_name, biller_key, bill_type, account_last4, total_due_paise, min_due_paise, due_date, is_sample)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """
            hdfc_id = conn.execute(
                bill_sql, ("HDFC Millennia Credit Card", "hdfc", "CREDIT_CARD", "4821", 14820_00, 1480_00, hdfc_due)
            ).lastrowid
            conn.execute(bill_sql, ("SBI SimplyCLICK Credit Card", "sbi", "CREDIT_CARD", "9012", 6450_00, 650_00, sbi_due))
            conn.execute(bill_sql, ("BESCOM Electricity Bill", "bescom", "UTILITY", "7734", 2180_00, 2180_00, bescom_due))

            emi_sql = """
                INSERT INTO card_emis (card_bill_id, merchant_name, monthly_amount_paise, total_months, paid_months, remaining_months, due_date, is_sample)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """
            conn.execute(emi_sql, (hdfc_id, "Samsung 4K TV", 3250_00, 12, 8, 4, hdfc_due))
            conn.execute(emi_sql, (hdfc_id, "LG Double Door Fridge", 3250_00, 9, 5, 4, hdfc_due))

            conn.execute(
                """
                INSERT INTO loan_emis (lender_name, item_name, monthly_amount_paise, total_months, paid_months, remaining_months, due_date, is_sample)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                ("Bajaj Finserv", "Voltas Split AC Loan", 2800_00, 10, 7, 3, bajaj_due),
            )

            sample_txns = [
                {"date": (today - timedelta(days=18)).isoformat(), "description": "Samsung 4K TV EMI (8 of 12)", "amount_paise": 3250_00},
                {"date": (today - timedelta(days=16)).isoformat(), "description": "LG Double Door Fridge EMI (5 of 9)", "amount_paise": 3250_00},
                {"date": (today - timedelta(days=12)).isoformat(), "description": "Apollo Pharmacy", "amount_paise": 1840_00},
                {"date": (today - timedelta(days=9)).isoformat(), "description": "More Supermarket", "amount_paise": 4120_00},
                {"date": (today - timedelta(days=4)).isoformat(), "description": "IndianOil Fuel Station", "amount_paise": 2360_00},
            ]
            conn.execute(
                """
                INSERT INTO statements (biller_name, account_last4, period_label, total_due_paise, min_due_paise, due_date, emi_tenure_available, transactions_json, is_sample, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, 1, ?)
                """,
                (
                    "HDFC Millennia Credit Card",
                    "4821",
                    today.strftime("%B %Y"),
                    14820_00,
                    1480_00,
                    hdfc_due,
                    json.dumps(sample_txns),
                    ist_now().isoformat(),
                ),
            )

    # ------------------------------------------------------------------ reads
    def get_bills(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM bills ORDER BY CASE WHEN status = 'PAID' THEN 1 ELSE 0 END, due_date ASC"
            ).fetchall()
            return [_decorate_bill(dict(r)) for r in rows]

    def get_bill_by_id(self, bill_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM bills WHERE id = ?", (bill_id,)).fetchone()
            return _decorate_bill(dict(row)) if row else None

    def get_card_emis(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT e.*, b.biller_name, b.biller_key, b.account_last4,
                       b.total_due_paise AS card_total_due_paise, b.min_due_paise AS card_min_due_paise,
                       b.status AS card_status
                FROM card_emis e
                JOIN bills b ON b.id = e.card_bill_id
                ORDER BY e.id ASC
                """
            ).fetchall()
            return [_decorate_card_emi(dict(r)) for r in rows]

    def get_loan_emis(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM loan_emis ORDER BY CASE WHEN status = 'PAID' THEN 1 ELSE 0 END, due_date ASC"
            ).fetchall()
            return [_decorate_loan(dict(r)) for r in rows]

    def get_loan_emi_by_id(self, loan_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM loan_emis WHERE id = ?", (loan_id,)).fetchone()
            return _decorate_loan(dict(row)) if row else None

    def get_statements(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM statements ORDER BY id DESC").fetchall()
            return [_decorate_statement(dict(r)) for r in rows]

    def get_statement_by_id(self, statement_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM statements WHERE id = ?", (statement_id,)).fetchone()
            return _decorate_statement(dict(row)) if row else None

    def get_entity_version(self, entity_type: str, entity_id: int) -> int | None:
        table = {"bill": "bills", "loan_emi": "loan_emis"}.get(entity_type)
        if table is None:
            return None
        with self._connect() as conn:
            row = conn.execute(f"SELECT version FROM {table} WHERE id = ?", (entity_id,)).fetchone()
            return int(row["version"]) if row else None

    # ----------------------------------------------------------------- writes
    def upsert_bbps_bill(
        self,
        biller_name: str,
        biller_key: str,
        bill_type: str,
        account_last4: str,
        total_due_paise: int,
        min_due_paise: int,
        due_date: str,
    ) -> dict[str, Any]:
        due_date = require_iso_date(due_date, "Due date")
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, version, is_sample FROM bills WHERE biller_key = ?", (biller_key,)
            ).fetchone()

            if existing and not existing["is_sample"]:
                # Never let simulated sandbox numbers overwrite a bill the user uploaded.
                raise RealBillProtectedError(biller_key)

            if existing:
                bill_id = existing["id"]
                conn.execute(
                    """
                    UPDATE bills
                    SET biller_name = ?, bill_type = ?, account_last4 = ?, total_due_paise = ?, min_due_paise = ?,
                        due_date = ?, status = 'UNPAID', version = ?, is_sample = 1
                    WHERE id = ?
                    """,
                    (biller_name, bill_type, account_last4, total_due_paise, min_due_paise, due_date,
                     existing["version"] + 1, bill_id),
                )
            else:
                bill_id = conn.execute(
                    """
                    INSERT INTO bills (biller_name, biller_key, bill_type, account_last4, total_due_paise, min_due_paise, due_date, status, version, is_sample)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'UNPAID', 1, 1)
                    """,
                    (biller_name, biller_key, bill_type, account_last4, total_due_paise, min_due_paise, due_date),
                ).lastrowid

            conn.execute(
                "INSERT INTO audit_logs (event_type, detail, created_at) VALUES (?, ?, ?)",
                ("DEMO_BILLER_FETCH", f"bill_id={bill_id} biller_key={biller_key} last4={account_last4}", ist_now().isoformat()),
            )
            row = conn.execute("SELECT * FROM bills WHERE id = ?", (bill_id,)).fetchone()
            return _decorate_bill(dict(row))

    def upsert_bbps_loan(
        self,
        lender_name: str,
        item_name: str,
        monthly_amount_paise: int,
        total_months: int,
        paid_months: int,
        due_date: str,
        account_last4: str,
    ) -> dict[str, Any]:
        due_date = require_iso_date(due_date, "Due date")
        remaining_months = max(0, total_months - paid_months)
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, version FROM loan_emis WHERE lender_name = ? AND item_name = ?",
                (lender_name, item_name),
            ).fetchone()

            if existing:
                loan_id = existing["id"]
                conn.execute(
                    """
                    UPDATE loan_emis
                    SET monthly_amount_paise = ?, total_months = ?, paid_months = ?, remaining_months = ?,
                        due_date = ?, status = 'UNPAID', version = ?, is_sample = 1
                    WHERE id = ?
                    """,
                    (monthly_amount_paise, total_months, paid_months, remaining_months, due_date,
                     existing["version"] + 1, loan_id),
                )
            else:
                loan_id = conn.execute(
                    """
                    INSERT INTO loan_emis (lender_name, item_name, monthly_amount_paise, total_months, paid_months, remaining_months, due_date, status, version, is_sample)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'UNPAID', 1, 1)
                    """,
                    (lender_name, item_name, monthly_amount_paise, total_months, paid_months, remaining_months, due_date),
                ).lastrowid

            conn.execute(
                "INSERT INTO audit_logs (event_type, detail, created_at) VALUES (?, ?, ?)",
                ("DEMO_LOAN_FETCH", f"loan_id={loan_id} lender={lender_name} last4={account_last4}", ist_now().isoformat()),
            )
            row = conn.execute("SELECT * FROM loan_emis WHERE id = ?", (loan_id,)).fetchone()
            return _decorate_loan(dict(row))

    def mark_entity_paid(self, entity_type: str, entity_id: int) -> dict[str, Any] | None:
        """Mark one bill or loan instalment paid. Calling it again changes nothing.

        The returned row has `already_paid` set to True when no change was made.
        """
        with self._connect() as conn:
            if entity_type == "bill":
                row = conn.execute("SELECT * FROM bills WHERE id = ?", (entity_id,)).fetchone()
                if not row:
                    return None
                if row["status"] == "PAID":
                    return {**_decorate_bill(dict(row)), "already_paid": True}
                conn.execute(
                    "UPDATE bills SET status = 'PAID', version = version + 1 WHERE id = ? AND status != 'PAID'",
                    (entity_id,),
                )
                conn.execute(
                    "INSERT INTO audit_logs (event_type, detail, created_at) VALUES (?, ?, ?)",
                    ("DEMO_BILL_MARKED_PAID", f"bill_id={entity_id}", ist_now().isoformat()),
                )
                updated = conn.execute("SELECT * FROM bills WHERE id = ?", (entity_id,)).fetchone()
                return {**_decorate_bill(dict(updated)), "already_paid": False}

            if entity_type == "loan_emi":
                row = conn.execute("SELECT * FROM loan_emis WHERE id = ?", (entity_id,)).fetchone()
                if not row:
                    return None
                if row["status"] == "PAID":
                    return {**_decorate_loan(dict(row)), "already_paid": True}
                new_paid = min(int(row["total_months"]), int(row["paid_months"]) + 1)
                new_remaining = max(0, int(row["total_months"]) - new_paid)
                conn.execute(
                    """
                    UPDATE loan_emis
                    SET status = 'PAID', paid_months = ?, remaining_months = ?, version = version + 1
                    WHERE id = ? AND status != 'PAID'
                    """,
                    (new_paid, new_remaining, entity_id),
                )
                conn.execute(
                    "INSERT INTO audit_logs (event_type, detail, created_at) VALUES (?, ?, ?)",
                    ("DEMO_LOAN_MARKED_PAID", f"loan_id={entity_id}", ist_now().isoformat()),
                )
                updated = conn.execute("SELECT * FROM loan_emis WHERE id = ?", (entity_id,)).fetchone()
                return {**_decorate_loan(dict(updated)), "already_paid": False}

            return None

    def upsert_parsed_statement(
        self,
        biller_name: str,
        biller_key: str,
        account_last4: str,
        period_label: str,
        total_due_paise: int,
        min_due_paise: int,
        due_date: str,
        parsed_emis: list[dict[str, Any]],
        transactions: list[dict[str, Any]],
        emi_tenure_available: bool,
        is_sample: bool = False,
    ) -> dict[str, Any]:
        due_date = require_iso_date(due_date, "Payment due date")
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, version FROM bills WHERE biller_key = ?", (biller_key,)
            ).fetchone()
            sample_flag = 1 if is_sample else 0

            if existing:
                bill_id = existing["id"]
                conn.execute(
                    """
                    UPDATE bills
                    SET biller_name = ?, account_last4 = ?, total_due_paise = ?, min_due_paise = ?, due_date = ?,
                        status = 'UNPAID', version = ?, is_sample = ?
                    WHERE id = ?
                    """,
                    (biller_name, account_last4, total_due_paise, min_due_paise, due_date,
                     existing["version"] + 1, sample_flag, bill_id),
                )
                conn.execute("DELETE FROM card_emis WHERE card_bill_id = ?", (bill_id,))
            else:
                bill_id = conn.execute(
                    """
                    INSERT INTO bills (biller_name, biller_key, bill_type, account_last4, total_due_paise, min_due_paise, due_date, status, version, is_sample)
                    VALUES (?, ?, 'CREDIT_CARD', ?, ?, ?, ?, 'UNPAID', 1, ?)
                    """,
                    (biller_name, biller_key, account_last4, total_due_paise, min_due_paise, due_date, sample_flag),
                ).lastrowid

            for emi in parsed_emis:
                conn.execute(
                    """
                    INSERT INTO card_emis (card_bill_id, merchant_name, monthly_amount_paise, total_months, paid_months, remaining_months, due_date, is_sample)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        bill_id,
                        emi["merchant_name"],
                        emi["monthly_amount_paise"],
                        emi.get("total_months"),
                        emi.get("paid_months"),
                        emi.get("remaining_months"),
                        due_date,
                        sample_flag,
                    ),
                )

            statement_id = conn.execute(
                """
                INSERT INTO statements (biller_name, account_last4, period_label, total_due_paise, min_due_paise, due_date, emi_tenure_available, transactions_json, is_sample, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    biller_name,
                    account_last4,
                    period_label,
                    total_due_paise,
                    min_due_paise,
                    due_date,
                    1 if emi_tenure_available else 0,
                    json.dumps(transactions),
                    sample_flag,
                    ist_now().isoformat(),
                ),
            ).lastrowid

            conn.execute(
                "INSERT INTO audit_logs (event_type, detail, created_at) VALUES (?, ?, ?)",
                ("STATEMENT_PARSED", f"statement_id={statement_id} bill_id={bill_id} is_sample={is_sample}", ist_now().isoformat()),
            )
            return {"statement_id": statement_id, "bill_id": bill_id}

    def record_payment_handoff(
        self,
        idempotency_token: str,
        entity_type: str,
        entity_id: int,
        biller_name: str,
        amount_paise: int,
        amount_type: str,
        upi_uri: str,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM payment_handoffs WHERE idempotency_token = ?", (idempotency_token,)
            ).fetchone()
            if existing:
                return dict(existing)

            conn.execute(
                """
                INSERT INTO payment_handoffs (idempotency_token, entity_type, entity_id, biller_name, amount_paise, amount_type, upi_uri, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (idempotency_token, entity_type, entity_id, biller_name, amount_paise, amount_type, upi_uri, ist_now().isoformat()),
            )
            row = conn.execute(
                "SELECT * FROM payment_handoffs WHERE idempotency_token = ?", (idempotency_token,)
            ).fetchone()
            return dict(row)

    def count_payment_handoffs(self) -> int:
        with self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM payment_handoffs").fetchone()[0])

    def has_only_sample_data(self) -> bool:
        with self._connect() as conn:
            real_count = conn.execute("SELECT COUNT(*) FROM bills WHERE is_sample = 0").fetchone()[0]
            return real_count == 0

    def log_audit(self, event_type: str, detail: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO audit_logs (event_type, detail, created_at) VALUES (?, ?, ?)",
                (event_type, detail, ist_now().isoformat()),
            )
