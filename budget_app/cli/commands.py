"""명령별 처리. 입력을 검증해 서비스를 호출하고 결과를 출력한다."""

import argparse
import sys
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import TypeVar

from ..decorators import EXIT_OK, logged, print_error
from ..domain import validators
from ..domain.models import (
    NewTransaction,
    SearchFilter,
    Transaction,
    TransactionChanges,
)
from ..errors import ValidationError
from ..services.backup import create_backup
from ..services.csv_service import CsvService
from ..services.ledger import BudgetService, CategoryService, TransactionService
from ..storage.repositories import BudgetStore, CategoryStore, TransactionRepository
from . import formatters

T = TypeVar("T")


class App:
    """데이터 폴더 하나에 대한 저장소와 서비스 묶음."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        transaction_repository = TransactionRepository(data_dir)
        category_store = CategoryStore(data_dir)
        budget_store = BudgetStore(data_dir)
        self.categories = CategoryService(category_store, transaction_repository)
        self.transactions = TransactionService(transaction_repository, self.categories)
        self.budgets = BudgetService(budget_store, transaction_repository)
        self.csv = CsvService(transaction_repository, self.categories, data_dir)

        data_dir.mkdir(parents=True, exist_ok=True)
        transaction_repository.initialize()
        budget_store.initialize()
        if category_store.initialize():
            names = ", ".join(category_store.names())
            print(f"[안내] 기본 카테고리를 생성했습니다: {names}", file=sys.stderr)


def ask(label: str, parse: Callable[[str], T]) -> T:
    """올바른 값이 들어올 때까지 다시 묻는다.

    parse는 문자열을 받아 값을 돌려주는 함수다. 반환 타입 T는 parse를 따라간다.
    """
    while True:
        try:
            return parse(input(f"{label}: "))
        except UnicodeDecodeError:
            print_error("읽을 수 없는 문자가 있습니다.", "UTF-8로 입력해 주세요.")
        except ValidationError as error:
            print_error(error.message, error.hint)


@logged
def add(app: App, args: argparse.Namespace) -> int:
    new_date = ask("날짜(YYYY-MM-DD)", validators.parse_date)
    new_type = ask("타입(income/expense)", validators.parse_type)

    def parse_registered(value: str) -> str:
        return app.categories.require(validators.parse_name(value))

    category = ask("카테고리", parse_registered)
    amount = ask("금액(양수)", validators.parse_amount)
    memo = ask("메모(선택)", validators.parse_text)
    tags = ask("태그(쉼표로 구분, 없으면 엔터)", validators.parse_tags)
    added = app.transactions.add(
        NewTransaction(new_type, new_date, amount, category, memo, tags)
    )
    print(f"[저장 완료] id={added.id}")
    return EXIT_OK


def _optional(value: str | None, parse: Callable[[str], T]) -> T | None:
    return None if value is None else parse(value)


def _print_transactions(app: App, rows: Iterable[Transaction], empty: str) -> None:
    width = formatters.category_width(app.categories.names())
    found = False
    for tx in rows:
        print(formatters.format_transaction(tx, width))
        found = True
    if not found:
        print(empty)


@logged
def list_transactions(app: App, args: argparse.Namespace) -> int:
    limit = validators.parse_count(args.limit)
    _print_transactions(app, app.transactions.list_recent(limit), "거래가 없습니다.")
    return EXIT_OK


@logged
def search(app: App, args: argparse.Namespace) -> int:
    criteria = SearchFilter(
        date_from=_optional(args.date_from, validators.parse_date),
        date_to=_optional(args.date_to, validators.parse_date),
        type=_optional(args.type, validators.parse_type),
        category=_optional(args.category, validators.parse_name),
        q=_optional(args.q, validators.parse_text),
        tag=_optional(args.tag, validators.parse_text),
    )
    validators.check_range(criteria.date_from, criteria.date_to)
    if criteria.category is not None:
        app.categories.require(criteria.category)
    _print_transactions(app, app.transactions.search(criteria), "검색 결과가 없습니다.")
    return EXIT_OK


@logged
def update(app: App, args: argparse.Namespace) -> int:
    transaction_id = validators.parse_id(args.id)
    changes = TransactionChanges(
        type=_optional(args.type, validators.parse_type),
        date=_optional(args.date, validators.parse_date),
        amount=_optional(args.amount, validators.parse_amount),
        category=_optional(args.category, validators.parse_name),
        memo=_optional(args.memo, validators.parse_text),
        tags=_optional(args.tags, validators.parse_tags),
    )
    if changes == TransactionChanges():
        raise ValidationError(
            "바꿀 항목이 없습니다.",
            "--date, --type, --category, --amount, --memo, --tags 중 하나 이상.",
        )
    app.transactions.update(transaction_id, changes)
    print(f"[수정 완료] id={transaction_id}")
    return EXIT_OK


@logged
def delete(app: App, args: argparse.Namespace) -> int:
    transaction_id = validators.parse_id(args.id)
    app.transactions.delete(transaction_id)
    print(f"[삭제 완료] id={transaction_id}")
    return EXIT_OK


@logged
def category_list(app: App, args: argparse.Namespace) -> int:
    for name in app.categories.names():
        print(f"- {formatters.clean(name)}")
    return EXIT_OK


def _category_name(args: argparse.Namespace) -> str:
    if args.name is None:
        return ask("카테고리명", validators.parse_name)
    return validators.parse_name(args.name)


@logged
def category_add(app: App, args: argparse.Namespace) -> int:
    name = _category_name(args)
    app.categories.add(name)
    print(f"[저장 완료] category={name}")
    return EXIT_OK


@logged
def category_remove(app: App, args: argparse.Namespace) -> int:
    name = _category_name(args)
    app.categories.remove(name)
    print(f"[삭제 완료] category={name}")
    return EXIT_OK


@logged
def summary(app: App, args: argparse.Namespace) -> int:
    month = validators.parse_month(args.month)
    top = validators.parse_count(args.top)
    print("\n".join(formatters.format_summary(app.budgets.summarize(month, top))))
    return EXIT_OK


@logged
def budget_set(app: App, args: argparse.Namespace) -> int:
    month = validators.parse_month(args.month)
    amount = validators.parse_amount(args.amount)
    app.budgets.set(month, amount)
    print(f"[저장 완료] {month} 예산 {amount}원")
    return EXIT_OK


@logged
def budget_show(app: App, args: argparse.Namespace) -> int:
    month = validators.parse_month(args.month)
    budget = app.budgets.get(month)
    if budget is None:
        print(f"{month}: 설정된 예산이 없습니다.")
    else:
        print(f"{month} 예산 {budget.amount}원")
    return EXIT_OK


@logged
def export(app: App, args: argparse.Namespace) -> int:
    month = _optional(args.month, validators.parse_month)
    date_from = _optional(args.date_from, validators.parse_date)
    date_to = _optional(args.date_to, validators.parse_date)
    if month is None and (date_from is None or date_to is None):
        raise ValidationError(
            "내보낼 기간이 필요합니다.",
            "--month YYYY-MM 또는 --from 과 --to 를 함께 지정해 주세요.",
        )
    validators.check_range(date_from, date_to)
    if month is not None:
        # 날짜는 문자열 순서가 곧 시간 순서라 31일이 없는 달에도 맞다.
        date_from = max(date_from or "", f"{month}-01")
        date_to = min(date_to or "9999-99-99", f"{month}-31")
    criteria = SearchFilter(date_from=date_from, date_to=date_to)
    count = app.csv.export(Path(args.out), app.transactions.search(criteria))
    print(f"[완료] {args.out} ({count} records)")
    return EXIT_OK


@logged
def import_transactions(app: App, args: argparse.Namespace) -> int:
    result = app.csv.import_file(Path(args.source))
    for number, reason in result.skipped:
        print(f"[건너뜀] {number}행: {formatters.clean(reason)}", file=sys.stderr)
    print(f"[완료] imported={result.imported}, skipped={len(result.skipped)}")
    return EXIT_OK


@logged
def backup(app: App, args: argparse.Namespace) -> int:
    path = create_backup(app.data_dir, datetime.now())
    print(f"[백업 완료] {path}")
    return EXIT_OK
