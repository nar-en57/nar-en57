"""Measure first load and replay in an isolated schema on a designated test DB."""

import argparse
import csv
import json
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

import psycopg
from psycopg import sql

from finance.contract import FIELDS
from finance.pipeline import initialize, load


def benchmark(pairs):
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn, tempfile.TemporaryDirectory() as tmp:
        schema = sql.Identifier("bench_" + uuid.uuid4().hex)
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        try:
            conn.execute(sql.SQL("SET search_path TO {}").format(schema))
            initialize(conn)
            paths = []
            for prefix in ["I", "B"]:
                path = Path(tmp) / f"{prefix}.csv"
                with path.open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(FIELDS)
                    writer.writerows((f"{prefix}{i}", f"REF{i}", "2026-01-01", "50.01")
                                     for i in range(pairs))
                paths.append(path)
            result = {"python": sys.version.split()[0], "postgres": conn.info.server_version,
                      "pairs": pairs, "runs": []}
            for label in ["first", "replay"]:
                start = time.perf_counter()
                counts = load(conn, *paths)
                elapsed = time.perf_counter() - start
                result["runs"].append(dict(kind=label, seconds=round(elapsed, 4), **counts))
            matched = conn.execute("SELECT count(*) FROM reconciliation WHERE status='matched'").fetchone()[0]
            if matched != pairs or result["runs"][1]["inserted"] != 0:
                raise RuntimeError("benchmark invariants failed")
            result["matched"] = matched
            return result
        finally:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairs", type=int, default=5000)
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    print(json.dumps(benchmark(args.pairs), indent=2))
