import unittest
from datetime import date

from finance.contract import parse


class ContractTests(unittest.TestCase):
    def test_money_and_date(self):
        self.assertEqual(parse(["I-1", "A", "2024-02-29", "0.01"]),
                         ("I-1", "A", date(2024, 2, 29), 1))

    def test_invalid_amounts(self):
        for value in ["0", "-1", "NaN", "1e2", "1.001", "1000000000000"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse(["ID", "REF", "2026-01-01", value])

    def test_malformed_keys_dates_or_width(self):
        for row in [["A", "", "2026-01-01", "1"], ["A", "R", "2026-02-30", "1"],
                    ["A", "R", "20260101", "1"], ["A", "R", "2026-01-01", "1", "extra"]]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                parse(row)
