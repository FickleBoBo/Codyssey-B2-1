"""저장 파일별 저장소. 파일 구조는 알지만 업무 규칙은 모른다."""

import itertools
from collections.abc import Iterable, Iterator
from dataclasses import asdict, replace
from pathlib import Path

from ..domain import validators
from ..domain.models import Budget, Transaction
from . import jsonl

DEFAULT_CATEGORIES: tuple[str, ...] = ("food", "transport", "rent", "salary", "etc")


class TransactionRepository:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "transactions.jsonl"
        self.meta_path = data_dir / "meta.json"

    def initialize(self) -> None:
        if not self.path.exists():
            jsonl.write_jsonl(self.path, [])

    def iter_all(self) -> Iterator[Transaction]:
        """저장된 순서대로 한 건씩 넘긴다."""
        for record in jsonl.read_jsonl(self.path):
            yield Transaction.from_record(record)

    def find(self, transaction_id: str) -> Transaction | None:
        for transaction in self.iter_all():
            if transaction.id == transaction_id:
                return transaction
        return None

    def add_many(self, items: list[Transaction]) -> list[Transaction]:
        """id를 발급하고 한 번의 파일 교체로 모두 저장한다."""
        if not items:
            return []
        first = self._reserve_numbers(len(items))
        added = [
            replace(item, id=validators.format_id(number))
            for number, item in enumerate(items, first)
        ]
        # chain: 기존 거래 뒤에 새 거래를 이어 붙인다.
        self._save(itertools.chain(self.iter_all(), added))
        return added

    def update(self, updated: Transaction) -> None:
        self._save(updated if tx.id == updated.id else tx for tx in self.iter_all())

    def delete(self, transaction_id: str) -> None:
        self._save(tx for tx in self.iter_all() if tx.id != transaction_id)

    def _save(self, transactions: Iterable[Transaction]) -> None:
        jsonl.write_jsonl(self.path, (asdict(tx) for tx in transactions))

    def _reserve_numbers(self, count: int) -> int:
        """다음 번호를 meta.json에 저장해 삭제한 id를 다시 쓰지 않는다."""
        records = list(jsonl.read_jsonl(self.meta_path))
        if records:
            first = records[0]["next_id"]
        else:
            numbers = (tx.sort_key[1] for tx in self.iter_all())
            first = max(numbers, default=0) + 1
        # 거래보다 먼저 저장한다. 중간에 죽으면 번호가 빌 뿐 겹치지 않는다.
        jsonl.write_jsonl(self.meta_path, [{"next_id": first + count}])
        return first


class CategoryStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "categories.jsonl"

    def initialize(self) -> bool:
        """파일이 없거나 비어 있으면 기본 카테고리를 만들고 True를 반환한다."""
        if self.names():
            return False
        self._save(DEFAULT_CATEGORIES)
        return True

    def names(self) -> list[str]:
        return [record["name"] for record in jsonl.read_jsonl(self.path)]

    def add(self, name: str) -> None:
        self._save([*self.names(), name])

    def remove(self, name: str) -> None:
        self._save([existing for existing in self.names() if existing != name])

    def _save(self, names: Iterable[str]) -> None:
        jsonl.write_jsonl(self.path, ({"name": name} for name in names))


class BudgetStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "budgets.jsonl"

    def initialize(self) -> None:
        if not self.path.exists():
            jsonl.write_jsonl(self.path, [])

    def get(self, month: str) -> Budget | None:
        return self._by_month().get(month)

    def save(self, budget: Budget) -> None:
        budgets = self._by_month()
        budgets[budget.month] = budget
        jsonl.write_jsonl(
            self.path, (asdict(budgets[month]) for month in sorted(budgets))
        )

    def _by_month(self) -> dict[str, Budget]:
        budgets = (Budget(**record) for record in jsonl.read_jsonl(self.path))
        return {budget.month: budget for budget in budgets}
