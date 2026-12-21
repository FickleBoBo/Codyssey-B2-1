"""CSV 가져오기/내보내기. 스키마: date,type,category,amount,memo,tags"""

import csv
from collections.abc import Iterable
from pathlib import Path

from ..domain import validators
from ..domain.models import ImportResult, NewTransaction, Transaction
from ..errors import ValidationError
from ..storage.repositories import TransactionRepository
from .ledger import CategoryService

REQUIRED_COLUMNS: tuple[str, ...] = ("date", "type", "category", "amount")
COLUMNS: tuple[str, ...] = (*REQUIRED_COLUMNS, "memo", "tags")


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

    def export(self, path: Path, rows: Iterable[Transaction]) -> int:
        """rows를 받은 순서대로 내보내고 건수를 반환한다."""
        self._check_output(path)
        count = 0
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(COLUMNS)
            for tx in rows:
                writer.writerow(
                    [tx.date, tx.type, tx.category, tx.amount, tx.memo]
                    + [",".join(tx.tags)]
                )
                count += 1
        return count

    def _check_output(self, path: Path) -> None:
        if path.is_dir():
            raise ValidationError(
                "--out이 폴더입니다.", "파일 이름까지 지정해 주세요. 예: export.csv"
            )
        folder = path.parent.resolve()
        # 원본 데이터를 덮어쓰지 않도록 데이터 폴더와 그 하위 폴더를 막는다.
        # samefile: 대소문자가 달라도 같은 폴더인지 알아낸다.
        if any(
            parent.exists() and parent.samefile(self._data_dir)
            for parent in [folder, *folder.parents]
        ):
            raise ValidationError(
                "데이터 폴더 안에는 내보낼 수 없습니다.",
                "--out을 다른 폴더로 지정해 주세요.",
            )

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
        if missing:
            raise ValidationError(
                f"CSV에 필수 열이 없습니다: {', '.join(missing)}",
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
