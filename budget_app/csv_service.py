"""CSV 가져오기/내보내기. 스키마: date,type,category,amount,memo,tags"""

import csv
from collections.abc import Iterator
from pathlib import Path

from . import storage, validators
from .errors import ValidationError
from .models import ImportResult, NewTransaction, SearchFilter, Transaction
from .repositories import TransactionRepository
from .services import CategoryService

REQUIRED_COLUMNS: tuple[str, ...] = ("date", "type", "category", "amount")
COLUMNS: tuple[str, ...] = (*REQUIRED_COLUMNS, "memo", "tags")


def _is_inside(path: Path, directory: Path) -> bool:
    target = path.resolve()
    return any(
        candidate.exists() and candidate.samefile(directory)
        for candidate in (target, *target.parents)
    )


class CsvService:
    def __init__(
        self,
        transactions: TransactionRepository,
        categories: CategoryService,
        data_dir: Path,
    ) -> None:
        self._transactions = transactions
        self._categories = categories
        self._data_dir = data_dir

    def export(self, path: Path, criteria: SearchFilter) -> int:
        """날짜 오름차순으로 내보내고 건수를 반환한다."""
        if _is_inside(path, self._data_dir):
            raise ValidationError(
                "데이터 폴더 안에는 내보낼 수 없습니다.",
                "원본 보호를 위해 --out을 다른 폴더로 지정해 주세요.",
            )
        count = 0
        with storage.atomic_write(path) as file:
            writer = csv.writer(file)
            writer.writerow(COLUMNS)
            for tx in self._matching(criteria):
                writer.writerow(
                    [tx.date, tx.type, tx.category, tx.amount, tx.memo]
                    + [",".join(tx.tags)]
                )
                count += 1
        return count

    def _matching(self, criteria: SearchFilter) -> Iterator[Transaction]:
        for tx in self._transactions.iter_oldest_first():
            if criteria.date_to and tx.date > criteria.date_to:
                return
            if criteria.matches(tx):
                yield tx

    def import_file(self, path: Path) -> ImportResult:
        """유효한 행을 한 번에 저장한다. 잘못된 행은 건너뛰고 사유를 남긴다."""
        valid: list[NewTransaction] = []
        skipped: list[tuple[int, str]] = []
        names = set(self._categories.names())
        try:
            with path.open(encoding="utf-8-sig", newline="") as file:
                rows = csv.reader(file, strict=True)
                header = self._read_header(next(rows, []))
                # 행 번호는 머리글을 1로 센 CSV 레코드 번호다.
                for number, row in enumerate(rows, 2):
                    if not any(cell.strip() for cell in row):
                        continue
                    try:
                        valid.append(self._parse_row(header, row, names))
                    except ValidationError as error:
                        skipped.append((number, error.message))
        except UnicodeDecodeError:
            raise ValidationError(
                "CSV 파일이 UTF-8이 아닙니다.", "UTF-8로 저장한 뒤 다시 시도해 주세요."
            ) from None
        except csv.Error as error:
            raise ValidationError(
                f"CSV 형식이 올바르지 않습니다: {error}",
                "따옴표가 짝이 맞는지 확인해 주세요. 저장된 내용은 없습니다.",
            ) from None
        self._transactions.add_many(valid)
        return ImportResult(len(valid), tuple(skipped))

    @staticmethod
    def _read_header(cells: list[str]) -> list[str]:
        header = [cell.strip() for cell in cells]
        missing = [name for name in REQUIRED_COLUMNS if name not in header]
        if missing or len(set(header)) != len(header):
            problem = f"없는 열: {', '.join(missing)}" if missing else "중복된 열"
            raise ValidationError(
                f"CSV 머리글이 올바르지 않습니다 ({problem}).",
                f"첫 줄을 {','.join(COLUMNS)} 형식으로 맞춰 주세요.",
            )
        return header

    @staticmethod
    def _parse_row(
        header: list[str], row: list[str], names: set[str]
    ) -> NewTransaction:
        if any(cell.strip() for cell in row[len(header) :]):
            raise ValidationError("열이 머리글보다 많습니다.", "쉼표를 확인해 주세요.")
        values = dict(zip(header, row, strict=False))
        category = validators.parse_name(values.get("category", ""))
        if category not in names:
            raise ValidationError(
                f"등록되지 않은 카테고리입니다: {category}", "category add로 등록"
            )
        return NewTransaction(
            type=validators.parse_type(values.get("type", "")),
            date=validators.parse_date(values.get("date", "")),
            amount=validators.parse_amount(values.get("amount", "")),
            category=category,
            memo=validators.parse_text(values.get("memo", "")),
            tags=validators.parse_tags(values.get("tags", "")),
        )
