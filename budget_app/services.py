"""업무 규칙. input()과 print()를 쓰지 않는다."""

import itertools
from collections import Counter
from collections.abc import Iterator

from .errors import ConflictError, NotFoundError, ValidationError
from .models import (
    Budget,
    MonthlySummary,
    NewTransaction,
    SearchFilter,
    Transaction,
    TransactionChanges,
)
from .repositories import BudgetStore, CategoryStore, TransactionRepository


class CategoryService:
    def __init__(
        self, categories: CategoryStore, transactions: TransactionRepository
    ) -> None:
        self._categories = categories
        self._transactions = transactions

    def names(self) -> list[str]:
        return self._categories.names()

    def require(self, name: str) -> str:
        """등록된 카테고리면 그대로 반환한다."""
        if name in self._categories.names():
            return name
        raise ValidationError(
            f"등록되지 않은 카테고리입니다: {name}",
            "category list로 확인하거나 category add로 등록해 주세요.",
        )

    def add(self, name: str) -> None:
        if name in self._categories.names():
            raise ConflictError(
                f"이미 있는 카테고리입니다: {name}", "category list로 확인해 주세요."
            )
        self._categories.add(name)

    def remove(self, name: str) -> None:
        names = self._categories.names()
        if name not in names:
            raise NotFoundError(
                f"없는 카테고리입니다: {name}", "category list로 확인해 주세요."
            )
        used = sum(
            1 for tx in self._transactions.iter_newest_first() if tx.category == name
        )
        if used:
            raise ConflictError(
                f"사용 중인 카테고리는 삭제할 수 없습니다: {name} ({used}건)",
                f"search --category {name} 로 확인한 뒤 수정하거나 삭제해 주세요.",
            )
        if len(names) == 1:
            # 비우면 다음 실행에서 기본 카테고리가 다시 생겨 지운 것이 되살아난다.
            raise ConflictError(
                f"마지막 카테고리는 삭제할 수 없습니다: {name}",
                "category add로 다른 카테고리를 먼저 등록해 주세요.",
            )
        self._categories.remove(name)


class TransactionService:
    def __init__(
        self, transactions: TransactionRepository, categories: CategoryService
    ) -> None:
        self._transactions = transactions
        self._categories = categories

    def add(self, new: NewTransaction) -> Transaction:
        self._categories.require(new.category)
        (added,) = self._transactions.add_many([new])
        return added

    def list_recent(self, limit: int) -> Iterator[Transaction]:
        return itertools.islice(self._transactions.iter_newest_first(), limit)

    def search(self, criteria: SearchFilter) -> Iterator[Transaction]:
        """최신순. 시작 날짜보다 과거에 도달하면 더 읽지 않는다."""
        for tx in self._transactions.iter_newest_first():
            if criteria.date_from and tx.date < criteria.date_from:
                return
            if criteria.matches(tx):
                yield tx

    def update(self, transaction_id: str, changes: TransactionChanges) -> Transaction:
        current = self._require(transaction_id)
        if changes.category is not None:
            self._categories.require(changes.category)
        updated = changes.apply(current)
        self._transactions.rewrite(drop_ids={transaction_id}, inserts=[updated])
        return updated

    def delete(self, transaction_id: str) -> None:
        self._require(transaction_id)
        self._transactions.rewrite(drop_ids={transaction_id})

    def _require(self, transaction_id: str) -> Transaction:
        found = self._transactions.find(transaction_id)
        if found is None:
            raise NotFoundError(
                f"없는 데이터입니다: {transaction_id}",
                "list 또는 search로 id를 확인해 주세요.",
            )
        return found


class BudgetService:
    def __init__(
        self, budgets: BudgetStore, transactions: TransactionRepository
    ) -> None:
        self._budgets = budgets
        self._transactions = transactions

    def set(self, month: str, amount: int) -> None:
        self._budgets.save(Budget(month, amount))

    def get(self, month: str) -> Budget | None:
        return self._budgets.get(month)

    def summarize(self, month: str, top: int) -> MonthlySummary:
        count = income = expense = 0
        by_category: Counter[str] = Counter()
        for tx in self._transactions.iter_newest_first():
            if tx.date[:7] < month:
                break  # 최신순이므로 이후에는 더 과거만 나온다.
            if tx.date[:7] > month:
                continue
            count += 1
            if tx.type == "income":
                income += tx.amount
            else:
                expense += tx.amount
                by_category[tx.category] += tx.amount
        # 금액이 큰 순서(-붙임), 금액이 같으면 이름순.
        ranked = sorted(by_category.items(), key=lambda item: (-item[1], item[0]))
        budget = self._budgets.get(month)
        return MonthlySummary(
            month=month,
            count=count,
            income=income,
            expense=expense,
            top_expenses=tuple(ranked[:top]),
            budget=None if budget is None else budget.amount,
        )
