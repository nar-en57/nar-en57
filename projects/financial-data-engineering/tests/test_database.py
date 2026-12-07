import os
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
from psycopg import sql

from finance.pipeline import initialize, load
from finance.report import dashboard, summarize

DATA = Path(__file__).resolve().parents[1] / "data"


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.dsn = os.environ["DATABASE_URL"]
        self.conn = psycopg.connect(self.dsn, autocommit=True)
        self.addCleanup(self.conn.close)
        self.schema = "test_finance_" + uuid.uuid4().hex
        identifier = sql.Identifier(self.schema)
        self.conn.execute(sql.SQL("CREATE SCHEMA {}").format(identifier))
        self.addCleanup(self.conn.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(identifier))
        self.path = sql.SQL("SET search_path TO {}").format(identifier)
        self.conn.execute(self.path)
        initialize(self.conn)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def fixture(self, name, lines):
        path = Path(self.temp.name) / name
        path.write_text("event_id,reference,posted_on,amount_inr\n" + lines, encoding="utf-8")
        return path

    def demo(self):
        return load(self.conn, DATA / "invoices.csv", DATA / "bank.csv")

    def test_replay_and_totals(self):
        self.assertEqual(self.demo()["inserted"], 9)
        self.assertEqual(self.demo()["duplicates"], 10)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM ledger_event").fetchone(), (9,))
        self.assertEqual(self.conn.execute("SELECT sum(inserted) FROM load_run").fetchone(), (9,))
        self.assertEqual(self.conn.execute("SELECT sum(variance_paise) FROM reconciliation").fetchone(),
                         (-21010,))

    def test_outcomes_and_report(self):
        self.demo()
        self.assertEqual(dict(self.conn.execute("SELECT reference,status FROM reconciliation")), {
            "DEMO-A": "matched", "DEMO-B": "outstanding_invoice", "DEMO-C": "amount_mismatch",
            "DEMO-D": "ambiguous", "DEMO-E": "unapplied_receipt"})
        html = dashboard(summarize(self.conn))
        self.assertIn("799.90", html)
        self.assertNotIn("DEMO-A", html)

    def test_failure_rolls_back_both_feeds(self):
        broken = self.fixture("bad.csv", "NEW,R,2026-01-01,0.999\n")
        with self.assertRaises(ValueError):
            load(self.conn, DATA / "invoices.csv", broken)
        for name in ["ledger_event", "load_run"]:
            self.assertEqual(self.conn.execute(sql.SQL("SELECT count(*) FROM {}").format(
                sql.Identifier(name))).fetchone(), (0,))

    def test_conflict_with_existing_event(self):
        self.demo()
        conflict = self.fixture("conflict.csv", "I01,DEMO-A,2026-01-01,9\n")
        with self.assertRaisesRegex(ValueError, "earlier load"):
            load(self.conn, conflict, DATA / "bank.csv")
        self.assertEqual(self.conn.execute("SELECT count(*) FROM load_run").fetchone(), (1,))

    def test_conflict_in_batch(self):
        conflict = self.fixture("conflict.csv", "I01,R,2026-01-01,8\nI01,R,2026-01-01,9\n")
        with self.assertRaisesRegex(ValueError, "in the batch"):
            load(self.conn, conflict, DATA / "bank.csv")

    def test_late_payment_settles_open_invoice(self):
        self.demo()
        late = self.fixture("late.csv", "B06,DEMO-B,2025-12-31,250\n")
        self.assertEqual(load(self.conn, self.fixture("empty.csv", ""), late)["inserted"], 1)
        self.assertEqual(self.conn.execute("SELECT status FROM reconciliation WHERE reference=%s",
                                           ("DEMO-B",)).fetchone(), ("matched",))

    def test_concurrent_replay(self):
        def run(_):
            with psycopg.connect(self.dsn, autocommit=True) as conn:
                conn.execute(self.path)
                return load(conn, DATA / "invoices.csv", DATA / "bank.csv")["inserted"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(run, range(2))), [0, 9])

    def test_header_drift(self):
        path = Path(self.temp.name) / "drift.csv"
        path.write_text("event_id,reference,posted_on,amount_usd\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "CSV header"):
            load(self.conn, path, DATA / "bank.csv")
