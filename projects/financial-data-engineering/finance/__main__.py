import argparse
import json
import os
from pathlib import Path

import psycopg

from .pipeline import initialize, load
from .report import dashboard, summarize


def main():
    parser = argparse.ArgumentParser(description="Reconcile synthetic INR receipts")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("init")
    ingest = commands.add_parser("load")
    ingest.add_argument("invoices", type=Path)
    ingest.add_argument("bank", type=Path)
    report = commands.add_parser("report")
    report.add_argument("output", type=Path)
    args = parser.parse_args()
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        if args.action == "init":
            initialize(conn)
        elif args.action == "load":
            print(json.dumps(load(conn, args.invoices, args.bank)))
        else:
            args.output.write_text(dashboard(summarize(conn)), encoding="utf-8")


if __name__ == "__main__":
    main()
