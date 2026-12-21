"""데이터 모델. 모두 변경 불가(frozen) dataclass."""

from dataclasses import asdict, dataclass
from typing import Any

from . import validators
from .errors import ValidationError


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
        return cls(id=transaction_id, **asdict(new))

    def to_record(self) -> dict[str, Any]:
        return {**asdict(self), "tags": list(self.tags)}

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
