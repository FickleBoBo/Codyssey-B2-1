"""저장 파일별 저장소. 파일 구조는 알지만 업무 규칙은 모른다."""

import heapq
import json
from collections.abc import Callable, Collection, Iterable, Iterator
from pathlib import Path
from typing import TypeVar

from . import storage, validators
from .errors import ValidationError
from .models import Budget, NewTransaction, Transaction

DEFAULT_CATEGORIES: tuple[str, ...] = ("food", "transport", "rent", "salary", "etc")

T = TypeVar("T")


def _convert(path: Path, record: storage.Record, factory: Callable[..., T]) -> T:
    try:
        return factory(record)
    except ValueError:
        content = json.dumps(record, ensure_ascii=False)
        raise storage.corrupt(path, content, "필드 오류") from None


def _category_name(record: storage.Record) -> str:
    try:
        return validators.parse_name(record["name"])
    except (KeyError, AttributeError, ValidationError) as error:
        raise ValueError(str(error)) from error


class TransactionRepository:
    """transactions.jsonl은 항상 (date, id 번호) 오름차순이다."""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "transactions.jsonl"
        self.meta_path = data_dir / "meta.json"

    def initialize(self) -> None:
        if not self.path.exists():
            storage.write_jsonl(self.path, [])

    def iter_oldest_first(self) -> Iterator[Transaction]:
        return self._ordered(storage.read_jsonl(self.path), descending=False)

    def iter_newest_first(self) -> Iterator[Transaction]:
        return self._ordered(storage.read_jsonl_reverse(self.path), descending=True)

    def _ordered(
        self, records: Iterable[storage.Record], *, descending: bool
    ) -> Iterator[Transaction]:
        """레코드를 Transaction으로 바꾸면서 정렬 순서가 맞는지 확인한다."""
        previous: tuple[str, int] | None = None
        for record in records:
            transaction = _convert(self.path, record, Transaction.from_record)
            key = transaction.sort_key
            if previous is None:
                in_order = True
            elif descending:
                in_order = key < previous
            else:
                in_order = key > previous
            if not in_order:
                content = json.dumps(record, ensure_ascii=False)
                raise storage.corrupt(self.path, content, "정렬 순서 또는 id 중복")
            previous = key
            yield transaction

    def find(self, transaction_id: str) -> Transaction | None:
        for transaction in self.iter_newest_first():
            if transaction.id == transaction_id:
                return transaction
        return None

    def add_many(self, items: list[NewTransaction]) -> list[Transaction]:
        """id를 발급하고 한 번의 파일 교체로 모두 저장한다."""
        if not items:
            return []
        first = self._reserve_numbers(len(items))
        added = [
            Transaction.from_new(validators.format_id(first + offset), item)
            for offset, item in enumerate(items)
        ]
        self.rewrite(inserts=added)
        return added

    def rewrite(
        self,
        drop_ids: Collection[str] = (),
        inserts: Iterable[Transaction] = (),
    ) -> None:
        """기존 거래에서 drop_ids를 빼고 inserts를 정렬 위치에 끼워 다시 쓴다."""
        # 괄호로 만든 제너레이터라 파일을 한 줄씩 읽으며 거른다.
        kept = (tx for tx in self.iter_oldest_first() if tx.id not in drop_ids)
        # merge는 정렬된 두 흐름을 앞에서부터 하나씩 비교해 합친다.
        merged = heapq.merge(
            kept,
            sorted(inserts, key=lambda tx: tx.sort_key),
            key=lambda tx: tx.sort_key,
        )
        storage.write_jsonl(self.path, (tx.to_record() for tx in merged))

    def _reserve_numbers(self, count: int) -> int:
        """번호를 거래보다 먼저 저장한다. 중간에 죽으면 번호가 빌 뿐 겹치지 않는다."""
        first = self._next_number()
        storage.write_jsonl(self.meta_path, [{"next_id": first + count}])
        return first

    def _next_number(self) -> int:
        records = list(storage.read_jsonl(self.meta_path))
        if not records:
            numbers = (tx.sort_key[1] for tx in self.iter_oldest_first())
            return max(numbers, default=0) + 1
        number = records[0].get("next_id")
        if type(number) is not int or number < 1:
            raise storage.corrupt(self.meta_path, json.dumps(records[0]), "next_id")
        return number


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
        return [
            _convert(self.path, record, _category_name)
            for record in storage.read_jsonl(self.path)
        ]

    def add(self, name: str) -> None:
        self._save([*self.names(), name])

    def remove(self, name: str) -> None:
        self._save([existing for existing in self.names() if existing != name])

    def _save(self, names: Iterable[str]) -> None:
        storage.write_jsonl(self.path, ({"name": name} for name in names))


class BudgetStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "budgets.jsonl"

    def initialize(self) -> None:
        if not self.path.exists():
            storage.write_jsonl(self.path, [])

    def get(self, month: str) -> Budget | None:
        return self._load().get(month)

    def save(self, budget: Budget) -> None:
        budgets = self._load()
        budgets[budget.month] = budget
        storage.write_jsonl(
            self.path, (budgets[month].to_record() for month in sorted(budgets))
        )

    def _load(self) -> dict[str, Budget]:
        budgets = (
            _convert(self.path, record, Budget.from_record)
            for record in storage.read_jsonl(self.path)
        )
        return {budget.month: budget for budget in budgets}
