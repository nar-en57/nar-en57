# Financial Data Engineering Platform

## Milestone 1 · Receivables reconciliation

A finance reviewer needs to tell which invoices were paid, which receipts have no invoice, and which apparent matches require investigation. This local Python and PostgreSQL demonstration ingests two independently arriving feeds. It preserves the original event identity and produces a reference-level exception queue and an aggregate HTML dashboard.

![Five reconciliation outcomes in the synthetic demo](evidence/dashboard.png)

[Open the portable HTML report after downloading](evidence/demo.html) · [Benchmark result](evidence/benchmark.json)

## Architecture

```mermaid
flowchart LR
    I[Invoice CSV] --> P[Python contract validation]
    B[Bank receipt CSV] --> P
    P --> S[PostgreSQL temporary staging via COPY]
    S --> C[Identity and conflict checks]
    C --> E[Immutable ledger events]
    C --> R[Committed run audit]
    E --> V[Reference-level SQL reconciliation]
    V --> H[Aggregate HTML report]
```

```mermaid
erDiagram
    LOAD_RUN ||--o{ LEDGER_EVENT : inserts
    LOAD_RUN {
        bigint run_id PK
        timestamptz committed_at
        bigint received
        bigint inserted
    }
    LEDGER_EVENT {
        text source PK
        text event_id PK
        text reference
        date posted_on
        bigint paise
        bigint run_id FK
    }
```

The ledger grain is one source event. Its composite key allows an invoice and bank receipt to use the same source ID independently. The report grain is one settlement reference. One invoice and one bank credit with equal amounts settle automatically. Missing sides, amount differences and multiple candidates go to review. Multiplicity takes precedence, including when several receipts sum exactly to the invoice.

## Run with Docker Compose

From this directory, copy `.env.example` to `.env` and supply a unique local password. The database lives on the Compose network with a named volume. No host database port is published.

```sh
docker compose up -d --wait db
docker compose build app
docker compose run --rm app init
docker compose run --rm app load data/invoices.csv data/bank.csv
docker compose run --rm app load data/invoices.csv data/bank.csv
docker compose run --name finance-demo-report app report /tmp/report.html
docker cp finance-demo-report:/tmp/report.html ./report.html
docker rm finance-demo-report
docker compose stop
```

Open `report.html` locally. The two runs should report 9 and 0 inserted events. The committed sample report also opens directly in a browser.

## Run with Python and PostgreSQL

Use Python 3.12 and a dedicated PostgreSQL 16 database. Set `DATABASE_URL` for that database in your environment. Supply credentials through PostgreSQL's password file or your local secret store. The demo role needs schema creation rights for tests and the benchmark. Keep it separate from operational accounts.

```sh
python -m pip install -r requirements.txt
python -m finance init
python -m finance load data/invoices.csv data/bank.csv
python -m finance report report.html
python -m unittest discover -s tests -v
python benchmark.py --pairs 5000
```

The CLI is the public interface for this milestone. Both input files require the exact header `event_id,reference,posted_on,amount_inr`. Use an empty header-only file when one feed has no new events. IDs are case-sensitive uppercase letters, digits, hyphens or underscores and start with a letter or digit. Dates use YYYY-MM-DD. Amounts are positive INR with at most two decimal places. All checked-in rows were invented for this demonstration.

## Data integrity and review

PostgreSQL COPY stages both feeds in one transaction. A conflicting payload under a previously seen identity rejects the batch. Identical duplicates collapse, and a successful replay writes only a run-audit row. A short table lock serializes the conflict check and insert across concurrent loaders. The contract uses integer paise for exact arithmetic. The SQL view reads current committed events, so late data changes the reconciliation without reprocessing an entire date range.

```sql
SELECT reference, status, billed_paise, bank_paise, variance_paise
FROM reconciliation WHERE status <> 'matched' ORDER BY reference;

SELECT run_id, received, inserted, received - inserted AS duplicates
FROM load_run ORDER BY run_id;
```

## Verification

Eleven tests passed on Python 3.12.14 and PostgreSQL 16.2 on Windows. They cover validation, five settlement outcomes, replay, late data, schema drift, conflicting IDs, concurrent writers, atomic rollback and aggregate reporting. The local vulnerability scan found no known advisories in the resolved runtime requirements on 7 December 2026. The included workflow defines dependency scanning and Linux/Compose verification for pull requests affecting this project.

A single loopback run generated 5,000 invoice/receipt pairs. PostgreSQL inserted 10,000 events in 0.3845 seconds. Replay took 0.1889 seconds, inserted zero events and preserved 5,000 matches. Timings cover validation, COPY, conflict checks and commit. Synthetic input generation and the final match-count query are outside the timer. These measurements describe one small workload on one machine.

## Limitations and next milestone

This version handles one currency, one ledger namespace and immutable positive invoice/receipt events. The operator reviews splits, refunds and corrections separately. The successful-run audit is transactional. Failed attempts produce a CLI error and roll back. The SQL view recalculates per-reference totals on read. Wider ingestion concurrency, correction workflows, persistent failure logs and source snapshots remain future work.

Next, introduce a date dimension and invoice and receipt facts in dbt, test uniqueness and relationships, and compare bounded backfills against a full rebuild. Then schedule the same loaders in Airflow and demonstrate recovery from a failed task. Local Python/PostgreSQL execution was verified. The Docker and GitHub-hosted paths require a runner with Docker.

## Interview prompts

- **Why distinguish an event ID from a reference?** Identity makes replay safe. The reference relates different business events and may legitimately have multiple candidates.
- **Why can zero variance require review?** Two receipts of INR 100 and INR 200 add up to an INR 300 invoice. The sum does not prove that the payment allocation was authorized.
- **What happens if the bank file fails halfway through?** A shared transaction removes staging changes and any uncommitted warehouse changes. Correct the feed and replay the pair.
- **Where will throughput stop scaling?** The writer lock serializes the merge, and the aggregate view scans ledger events. Measure lock wait and query plans before partitioning or materializing balances.
