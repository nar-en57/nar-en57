"""Bulk-load both feeds atomically. A source event is immutable."""

from pathlib import Path

from .contract import records

SCHEMA = Path(__file__).with_name("schema.sql")


def initialize(conn):
    with conn.transaction():
        conn.execute(SCHEMA.read_text(encoding="utf-8"))


def load(conn, invoices, bank):
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("""CREATE TEMP TABLE incoming (
            source text, event_id text, reference text, posted_on date, paise bigint
        ) ON COMMIT DROP""")
        with cur.copy("COPY incoming FROM STDIN") as writer:
            for source, path in (("invoice", invoices), ("bank", bank)):
                for record in records(path):
                    writer.write_row((source, *record))
        # Serialize the check and insert across writers after staging is complete.
        cur.execute("LOCK TABLE ledger_event IN SHARE ROW EXCLUSIVE MODE")
        cur.execute("""SELECT 1 FROM incoming GROUP BY source, event_id
            HAVING count(DISTINCT (reference, posted_on, paise)) > 1 LIMIT 1""")
        if cur.fetchone():
            raise ValueError("same event key has conflicting records in the batch")
        cur.execute("""SELECT 1 FROM incoming i JOIN ledger_event e USING (source, event_id)
            WHERE (i.reference, i.posted_on, i.paise) <>
                  (e.reference, e.posted_on, e.paise) LIMIT 1""")
        if cur.fetchone():
            raise ValueError("event conflicts with an earlier load")
        cur.execute("""INSERT INTO load_run(received, inserted)
            SELECT count(*), 0 FROM incoming RETURNING run_id, received""")
        run_id, received = cur.fetchone()
        cur.execute("""INSERT INTO ledger_event(source, event_id, reference, posted_on, paise, run_id)
            SELECT DISTINCT source, event_id, reference, posted_on, paise, %s FROM incoming
            ON CONFLICT (source, event_id) DO NOTHING""", (run_id,))
        inserted = cur.rowcount
        cur.execute("UPDATE load_run SET inserted = %s WHERE run_id = %s", (inserted, run_id))
    return {"run_id": run_id, "received": received, "inserted": inserted,
            "duplicates": received - inserted}
