"""Strict input contract. Identifiers are synthetic business keys."""

import csv
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

FIELDS = ["event_id", "reference", "posted_on", "amount_inr"]
KEY = re.compile(r"[A-Z0-9][A-Z0-9_-]{0,63}")
MONEY = re.compile(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,2})?")


def parse(values):
    event_id, reference, posted_on, amount = values
    if not all(KEY.fullmatch(value) for value in (event_id, reference)):
        raise ValueError("invalid business key")
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", posted_on):
        raise ValueError("expected YYYY-MM-DD")
    if not MONEY.fullmatch(amount) or Decimal(amount) <= 0:
        raise ValueError("expected positive INR with at most two decimal places")
    return event_id, reference, date.fromisoformat(posted_on), int(Decimal(amount) * 100)


def records(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != FIELDS:
            raise ValueError("unexpected CSV header")
        for values in reader:
            try:
                yield parse(values)
            except ValueError as exc:
                raise ValueError(f"invalid record at line {reader.line_num}") from exc
