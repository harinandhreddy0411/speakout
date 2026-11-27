import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Any, Iterator
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def ist_now() -> datetime:
    return datetime.now(IST)


def ist_today() -> date:
    return ist_now().date()


class LedgerRepository:
    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or os.getenv("SPEAKOUT_DB_PATH", "/tmp/speakout_ledger.db")
        parent = os.path.dirname(self.db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._init_schema()
        self._seed_if_empty()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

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
                    total_due INTEGER NOT NULL,
                    min_due INTEGER NOT NULL,
                    due_date TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'UNPAID',
                    version INTEGER NOT NULL DEFAULT 1,
                    is_sample INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS card_emis (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    card_bill_id INTEGER NOT NULL REFERENCES bills(id) ON DELETE CASCADE,
                    merchant_name TEXT NOT NULL,
                    monthly_amount INTEGER NOT NULL,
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
                    monthly_amount INTEGER NOT NULL,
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
                    total_due INTEGER NOT NULL,
                    min_due INTEGER NOT NULL,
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
                    amount INTEGER NOT NULL,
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

            cur = conn.execute(
                """
                INSERT INTO bills (biller_name, biller_key, bill_type, account_last4, total_due, min_due, due_date, is_sample)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                ("HDFC Millennia Credit Card", "hdfc", "CREDIT_CARD", "4821", 14820, 1480, hdfc_due),
            )
            hdfc_id = cur.lastrowid

            conn.execute(
                """
                INSERT INTO bills (biller_name, biller_key, bill_type, account_last4, total_due, min_due, due_date, is_sample)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                ("SBI SimplyCLICK Credit Card", "sbi", "CREDIT_CARD", "9012", 6450, 650, sbi_due),
            )

            conn.execute(
                """
                INSERT INTO bills (biller_name, biller_key, bill_type, account_last4, total_due, min_due, due_date, is_sample)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                ("BESCOM Electricity Bill", "bescom", "UTILITY", "7734", 2180, 2180, bescom_due),
            )

            conn.execute(
                """
                INSERT INTO card_emis (card_bill_id, merchant_name, monthly_amount, total_months, paid_months, remaining_months, due_date, is_sample)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (hdfc_id, "Samsung 4K TV", 3250, 12, 8, 4, hdfc_due),
            )

            conn.execute(
                """
                INSERT INTO card_emis (card_bill_id, merchant_name, monthly_amount, total_months, paid_months, remaining_months, due_date, is_sample)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (hdfc_id, "LG Double Door Fridge", 3250, 9, 5, 4, hdfc_due),
            )

            conn.execute(
                """
                INSERT INTO loan_emis (lender_name, item_name, monthly_amount, total_months, paid_months, remaining_months, due_date, is_sample)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                ("Bajaj Finserv", "Voltas Split AC Loan", 2800, 10, 7, 3, bajaj_due),
            )

            sample_txns = [
                {"date": (today - timedelta(days=18)).isoformat(), "description": "Samsung 4K TV EMI (8 of 12)", "amount": 3250},
                {"date": (today - timedelta(days=16)).isoformat(), "description": "LG Double Door Fridge EMI (5 of 9)", "amount": 3250},
                {"date": (today - timedelta(days=12)).isoformat(), "description": "Apollo Pharmacy", "amount": 1840},
                {"date": (today - timedelta(days=9)).isoformat(), "description": "More Supermarket", "amount": 4120},
                {"date": (today - timedelta(days=4)).isoformat(), "description": "IndianOil Fuel Station", "amount": 2360},
            ]
            period_label = today.strftime("%B %Y")
            conn.execute(
                """
                INSERT INTO statements (biller_name, account_last4, period_label, total_due, min_due, due_date, emi_tenure_available, transactions_json, is_sample, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, 1, ?)
                """,
                (
                    "HDFC Millennia Credit Card",
                    "4821",
                    period_label,
                    14820,
                    1480,
                    hdfc_due,
                    json.dumps(sample_txns),
                    ist_now().isoformat(),
                ),
            )

    def get_bills(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM bills ORDER BY due_date ASC").fetchall()
            return [dict(r) for r in rows]

    def get_bill_by_id(self, bill_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM bills WHERE id = ?", (bill_id,)).fetchone()
            return dict(row) if row else None

    def get_card_emis(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT e.*, b.biller_name, b.biller_key, b.account_last4, b.total_due AS card_total_due, b.min_due AS card_min_due
                FROM card_emis e
                JOIN bills b ON b.id = e.card_bill_id
                ORDER BY e.id ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_loan_emis(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM loan_emis ORDER BY due_date ASC").fetchall()
            return [dict(r) for r in rows]

    def get_loan_emi_by_id(self, loan_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM loan_emis WHERE id = ?", (loan_id,)).fetchone()
            return dict(row) if row else None

    def get_statements(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM statements ORDER BY id DESC").fetchall()
            result = []
            for r in rows:
                item = dict(r)
                item["transactions"] = json.loads(item.pop("transactions_json"))
                result.append(item)
            return result

    def get_statement_by_id(self, statement_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM statements WHERE id = ?", (statement_id,)).fetchone()
            if not row:
                return None
            item = dict(row)
            item["transactions"] = json.loads(item.pop("transactions_json"))
            return item

    def upsert_parsed_statement(
        self,
        biller_name: str,
        biller_key: str,
        account_last4: str,
        period_label: str,
        total_due: int,
        min_due: int,
        due_date: str,
        parsed_emis: list[dict[str, Any]],
        transactions: list[dict[str, Any]],
        emi_tenure_available: bool,
        is_sample: bool = False,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, version FROM bills WHERE biller_key = ?", (biller_key,)
            ).fetchone()
            sample_flag = 1 if is_sample else 0

            if existing:
                bill_id = existing["id"]
                new_version = existing["version"] + 1
                conn.execute(
                    """
                    UPDATE bills
                    SET biller_name = ?, account_last4 = ?, total_due = ?, min_due = ?, due_date = ?, version = ?, is_sample = ?
                    WHERE id = ?
                    """,
                    (biller_name, account_last4, total_due, min_due, due_date, new_version, sample_flag, bill_id),
                )
                conn.execute("DELETE FROM card_emis WHERE card_bill_id = ?", (bill_id,))
            else:
                cur = conn.execute(
                    """
                    INSERT INTO bills (biller_name, biller_key, bill_type, account_last4, total_due, min_due, due_date, version, is_sample)
                    VALUES (?, ?, 'CREDIT_CARD', ?, ?, ?, ?, 1, ?)
                    """,
                    (biller_name, biller_key, account_last4, total_due, min_due, due_date, sample_flag),
                )
                bill_id = cur.lastrowid

            for emi in parsed_emis:
                conn.execute(
                    """
                    INSERT INTO card_emis (card_bill_id, merchant_name, monthly_amount, total_months, paid_months, remaining_months, due_date, is_sample)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        bill_id,
                        emi["merchant_name"],
                        emi["monthly_amount"],
                        emi.get("total_months"),
                        emi.get("paid_months"),
                        emi.get("remaining_months"),
                        due_date,
                        sample_flag,
                    ),
                )

            cur = conn.execute(
                """
                INSERT INTO statements (biller_name, account_last4, period_label, total_due, min_due, due_date, emi_tenure_available, transactions_json, is_sample, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    biller_name,
                    account_last4,
                    period_label,
                    total_due,
                    min_due,
                    due_date,
                    1 if emi_tenure_available else 0,
                    json.dumps(transactions),
                    sample_flag,
                    ist_now().isoformat(),
                ),
            )
            statement_id = cur.lastrowid

        self.log_audit("STATEMENT_PARSED", f"statement_id={statement_id} bill_id={bill_id} is_sample={is_sample}")
        return {"statement_id": statement_id, "bill_id": bill_id}

    def record_payment_handoff(
        self,
        idempotency_token: str,
        entity_type: str,
        entity_id: int,
        biller_name: str,
        amount: int,
        amount_type: str,
        upi_uri: str,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM payment_handoffs WHERE idempotency_token = ?",
                (idempotency_token,),
            ).fetchone()
            if existing:
                return dict(existing)

            conn.execute(
                """
                INSERT INTO payment_handoffs (idempotency_token, entity_type, entity_id, biller_name, amount, amount_type, upi_uri, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    idempotency_token,
                    entity_type,
                    entity_id,
                    biller_name,
                    amount,
                    amount_type,
                    upi_uri,
                    ist_now().isoformat(),
                ),
            )
            row = conn.execute(
                "SELECT * FROM payment_handoffs WHERE idempotency_token = ?",
                (idempotency_token,),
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