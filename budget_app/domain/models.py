"""데이터 모델. 모두 변경 불가(frozen) dataclass."""

from dataclasses import asdict, dataclass, replace
from typing import Any

from ..errors import ValidationError
from . import validators


@dataclass(frozen=True)
class NewTransaction:
    """아직 id가 없는, 검증을 마친 거래."""

    type: str
    date: str
    amount: int
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Transaction:
    id: str
    type: str
    date: str
    amount: int
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()

    @property
    def sort_key(self) -> tuple[str, int]:
        return (self.date, validators.id_number(self.id))

    @classmethod
    def from_new(cls, transaction_id: str, new: NewTransaction) -> "Transaction":
        return cls(
            id=transaction_id,
            type=new.type,
            date=new.date,
            amount=new.amount,
            category=new.category,
            memo=new.memo,
            tags=new.tags,
        )

    def to_record(self) -> dict[str, Any]:
        record = asdict(self)
        record["tags"] = list(self.tags)  # JSON에는 튜플이 없다.
        return record

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> "Transaction":
        """저장된 값을 복원한다. 규칙에 어긋나면 ValueError."""
        try:
            amount, memo, tags = record["amount"], record["memo"], record["tags"]
            if type(amount) is not int or amount <= 0:
                raise ValueError("amount")
            if not isinstance(memo, str) or not isinstance(tags, list):
                raise ValueError("memo/tags")
            if not all(isinstance(tag, str) for tag in tags):
                raise ValueError("tags")
            return cls(
                id=validators.parse_id(record["id"]),
                type=validators.parse_type(record["type"]),
                date=validators.parse_date(record["date"]),
                amount=amount,
                category=validators.parse_name(record["category"]),
                memo=memo,
                tags=tuple(tags),
            )
        except (KeyError, TypeError, AttributeError, ValidationError) as error:
            raise ValueError(str(error)) from error


@dataclass(frozen=True)
class SearchFilter:
    """지정한 조건을 모두 만족해야 일치한다. None은 조건 없음."""

    date_from: str | None = None
    date_to: str | None = None
    type: str | None = None
    category: str | None = None
    q: str | None = None
    tag: str | None = None

    def matches(self, tx: Transaction) -> bool:
        return (
            (self.date_from is None or tx.date >= self.date_from)
            and (self.date_to is None or tx.date <= self.date_to)
            and (self.type is None or tx.type == self.type)
            and (self.category is None or tx.category == self.category)
            and (self.q is None or self.q.casefold() in tx.memo.casefold())
            and (self.tag is None or self.tag in tx.tags)
        )


@dataclass(frozen=True)
class TransactionChanges:
    """update에서 바꿀 값. None은 그대로 둔다."""

    type: str | None = None
    date: str | None = None
    amount: int | None = None
    category: str | None = None
    memo: str | None = None
    tags: tuple[str, ...] | None = None

    def apply(self, tx: Transaction) -> Transaction:
        """바꿀 값만 반영한 새 거래를 만든다. 원래 거래는 그대로다."""
        changes = {}
        for name, value in asdict(self).items():
            if value is not None:
                changes[name] = value
        return replace(tx, **changes)


@dataclass(frozen=True)
class MonthlySummary:
    month: str
    count: int
    income: int
    expense: int
    top_expenses: tuple[tuple[str, int], ...]
    budget: int | None

    @property
    def balance(self) -> int:
        return self.income - self.expense

    @property
    def budget_usage(self) -> float | None:
        """예산 대비 지출 비율(%)."""
        return None if self.budget is None else self.expense / self.budget * 100

    @property
    def over_budget(self) -> int:
        """예산을 넘긴 금액. 넘지 않았거나 예산이 없으면 0."""
        return 0 if self.budget is None else max(self.expense - self.budget, 0)


@dataclass(frozen=True)
class ImportResult:
    imported: int
    skipped: tuple[tuple[int, str], ...]  # (행 번호, 사유) 목록


@dataclass(frozen=True)
class Budget:
    month: str
    amount: int

    def to_record(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> "Budget":
        try:
            amount = record["amount"]
            if type(amount) is not int or amount <= 0:
                raise ValueError("amount")
            return cls(validators.parse_month(record["month"]), amount)
        except (KeyError, TypeError, AttributeError, ValidationError) as error:
            raise ValueError(str(error)) from error
