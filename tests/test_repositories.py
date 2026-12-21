import tempfile
import unittest
from pathlib import Path

from budget_app.errors import CorruptDataError
from budget_app.models import Budget, NewTransaction
from budget_app.repositories import (
    DEFAULT_CATEGORIES,
    BudgetStore,
    CategoryStore,
    TransactionRepository,
)


def new(date: str, amount: int = 100) -> NewTransaction:
    return NewTransaction("expense", date, amount, "food")


class RepositoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data_dir = Path(temp.name) / "data"
        self.repo = TransactionRepository(self.data_dir)

    def ids(self):
        return [tx.id for tx in self.repo.iter_newest_first()]

    def test_past_date_is_inserted_in_order(self):
        self.repo.add_many([new("2024-01-10")])
        self.repo.add_many([new("2024-01-01")])
        self.repo.add_many([new("2024-01-10")])
        self.assertEqual(self.ids(), ["TX-000003", "TX-000001", "TX-000002"])

    def test_deleted_id_is_not_reused(self):
        self.repo.add_many([new("2024-01-01"), new("2024-01-02")])
        self.repo.rewrite(drop_ids={"TX-000002"})
        (added,) = self.repo.add_many([new("2024-01-03")])
        self.assertEqual(added.id, "TX-000003")

    def test_missing_meta_is_recovered(self):
        self.repo.add_many([new("2024-01-02"), new("2024-01-01")])
        self.repo.meta_path.unlink()
        (added,) = self.repo.add_many([new("2024-01-03")])
        self.assertEqual(added.id, "TX-000003")

    def test_unsorted_file_is_corrupt(self):
        self.repo.add_many([new("2024-01-01"), new("2024-01-02")])
        lines = self.repo.path.read_text(encoding="utf-8").splitlines()
        for content in (lines[::-1], [lines[0], lines[0]]):
            self.repo.path.write_text("\n".join(content), encoding="utf-8")
            for reader in (self.repo.iter_oldest_first, self.repo.iter_newest_first):
                with self.assertRaises(CorruptDataError):
                    list(reader())

    def test_categories(self):
        store = CategoryStore(self.data_dir)
        self.assertTrue(store.initialize())
        self.assertFalse(store.initialize())
        store.add("식비")
        store.remove("food")
        self.assertEqual(store.names(), [*DEFAULT_CATEGORIES[1:], "식비"])

    def test_budget_is_replaced_per_month(self):
        store = BudgetStore(self.data_dir)
        store.save(Budget("2024-02", 1))
        store.save(Budget("2024-01", 2))
        store.save(Budget("2024-02", 3))
        self.assertEqual(store.get("2024-02"), Budget("2024-02", 3))
        self.assertIsNone(store.get("2024-03"))


if __name__ == "__main__":
    unittest.main()
