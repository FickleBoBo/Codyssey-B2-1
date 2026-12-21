import unittest

from budget_app import validators as v
from budget_app.errors import ValidationError
from budget_app.models import Transaction


class ValidatorTest(unittest.TestCase):
    def assert_rejected(self, parser, *values):
        for value in values:
            with self.subTest(parser=parser.__name__, value=value):
                with self.assertRaises(ValidationError):
                    parser(value)

    def test_date(self):
        self.assertEqual(v.parse_date(" 2024-02-29 "), "2024-02-29")
        self.assert_rejected(
            v.parse_date,
            "2023-02-29",
            "2024-13-40",
            "2024-1-5",
            "20240115",
            "0000-01-01",
            "２０２４-01-15",
            "",
        )

    def test_month(self):
        self.assertEqual(v.parse_month("2024-12"), "2024-12")
        self.assert_rejected(v.parse_month, "2024-00", "2024-13", "2024-1", "0000-01")

    def test_amount(self):
        self.assertEqual(v.parse_amount("15000"), 15000)
        self.assert_rejected(
            v.parse_amount, "0", "-1", "+1", "1_000", "1,000", "1.5", "１", "9" * 5000
        )

    def test_type_and_name(self):
        self.assertEqual(v.parse_type("income"), "income")
        self.assert_rejected(v.parse_type, "Income", "지출", "")
        self.assertEqual(v.parse_name(" 식비 "), "식비")
        self.assert_rejected(v.parse_name, "  ", "a\tb", "x" * 31, "\udcff")

    def test_tags(self):
        self.assertEqual(v.parse_tags(" a, b,,a , c "), ("a", "b", "c"))
        self.assertEqual(v.parse_tags(""), ())

    def test_id(self):
        self.assertEqual(v.parse_id("tx-000012"), "TX-000012")
        self.assertEqual(v.format_id(1_000_000), "TX-1000000")
        self.assert_rejected(v.parse_id, "12", "TX-12", "TX-00001a")

    def test_range(self):
        v.check_range("2024-01-01", "2024-01-01")
        v.check_range(None, "2024-01-01")
        with self.assertRaises(ValidationError):
            v.check_range("2024-01-02", "2024-01-01")


class ModelTest(unittest.TestCase):
    def test_record_round_trip(self):
        tx = Transaction("TX-000001", "expense", "2024-01-15", 100, "food", "점심")
        self.assertEqual(Transaction.from_record(tx.to_record()), tx)

    def test_bad_record(self):
        good = Transaction("TX-000001", "expense", "2024-01-15", 100, "food")
        for key, value in [("amount", "100"), ("amount", True), ("tags", "a")]:
            with self.subTest(key=key, value=value):
                with self.assertRaises(ValueError):
                    Transaction.from_record({**good.to_record(), key: value})
        with self.assertRaises(ValueError):
            Transaction.from_record({"id": "TX-000001"})


if __name__ == "__main__":
    unittest.main()
