CREATE TABLE IF NOT EXISTS load_run (
    run_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    committed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    received bigint NOT NULL CHECK (received >= 0),
    inserted bigint NOT NULL CHECK (inserted BETWEEN 0 AND received)
);

CREATE TABLE IF NOT EXISTS ledger_event (
    source text NOT NULL CHECK (source IN ('invoice', 'bank')),
    event_id text NOT NULL,
    reference text NOT NULL,
    posted_on date NOT NULL,
    paise bigint NOT NULL CHECK (paise > 0),
    run_id bigint NOT NULL REFERENCES load_run,
    PRIMARY KEY (source, event_id)
);
CREATE INDEX IF NOT EXISTS ix_ledger_reference ON ledger_event(reference);

CREATE OR REPLACE VIEW reconciliation AS
WITH balance AS (
    SELECT reference,
        count(*) FILTER (WHERE source = 'invoice') AS invoices,
        count(*) FILTER (WHERE source = 'bank') AS receipts,
        coalesce(sum(paise) FILTER (WHERE source = 'invoice'), 0) AS billed_paise,
        coalesce(sum(paise) FILTER (WHERE source = 'bank'), 0) AS bank_paise
    FROM ledger_event GROUP BY reference
)
SELECT *, bank_paise - billed_paise AS variance_paise,
    CASE WHEN invoices > 1 OR receipts > 1 THEN 'ambiguous'
         WHEN invoices = 0 THEN 'unapplied_receipt'
         WHEN receipts = 0 THEN 'outstanding_invoice'
         WHEN bank_paise <> billed_paise THEN 'amount_mismatch'
         ELSE 'matched' END AS status
FROM balance;
