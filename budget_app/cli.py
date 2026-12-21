"""명령행 해석, 입력, 출력. 각 명령은 서비스를 호출한다."""

import argparse
import logging
import sys
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import NoReturn, TypeVar

from . import formatters, validators
from .backup import create_backup
from .csv_service import CsvService
from .decorators import (
    EXIT_OK,
    EXIT_USAGE,
    handle_errors,
    logged,
    logger,
    print_error,
)
from .errors import ValidationError
from .models import (
    NewTransaction,
    SearchFilter,
    Transaction,
    TransactionChanges,
)
from .repositories import BudgetStore, CategoryStore, TransactionRepository
from .services import BudgetService, CategoryService, TransactionService

DEFAULT_DATA_DIR = "data"
DEFAULT_LIMIT = "20"
DEFAULT_TOP = "3"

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
    """올바른 값이 들어올 때까지 다시 묻는다."""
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
    category = ask(
        "카테고리",
        lambda value: app.categories.require(validators.parse_name(value)),
    )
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
    count = app.csv.export(Path(args.out), criteria)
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


class Parser(argparse.ArgumentParser):
    """사용법 오류도 [오류]/[힌트] 형식으로 출력한다."""

    def __init__(self, *args, **kwargs) -> None:
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> NoReturn:
        print_error(
            f"명령 사용법이 올바르지 않습니다: {message}",
            f"{self.prog} --help 로 사용법을 확인해 주세요.",
        )
        sys.exit(EXIT_USAGE)


def _add_period(parser: argparse.ArgumentParser) -> None:
    # from은 예약어라 속성 이름을 따로 지정한다.
    parser.add_argument("--from", dest="date_from", help="시작 날짜 (포함)")
    parser.add_argument("--to", dest="date_to", help="종료 날짜 (포함)")


def build_parser() -> argparse.ArgumentParser:
    # 기본값을 SUPPRESS로 두어야 명령 앞에 준 --data-dir을 하위 파서가 덮지 않는다.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--data-dir",
        default=argparse.SUPPRESS,
        help=f"데이터 폴더 (기본: ./{DEFAULT_DATA_DIR})",
    )

    parser = Parser(
        prog="python -m budget_app", description="콘솔 가계부", parents=[common]
    )
    commands = parser.add_subparsers(title="명령", required=True, metavar="<command>")

    def command(
        group, name: str, help_text: str, handler=None
    ) -> argparse.ArgumentParser:
        sub = group.add_parser(
            name, help=help_text, description=help_text, parents=[common]
        )
        if handler:
            sub.set_defaults(handler=handler)
        return sub

    command(commands, "add", "거래 추가 (대화형)", add)

    sub = command(commands, "list", "최신순 거래 목록", list_transactions)
    sub.add_argument(
        "--limit", default=DEFAULT_LIMIT, help=f"출력 건수 (기본: {DEFAULT_LIMIT})"
    )

    sub = command(commands, "search", "조건 검색 (최신순)", search)
    _add_period(sub)
    sub.add_argument("--category", help="카테고리")
    sub.add_argument("--type", help="income 또는 expense")
    sub.add_argument("--q", help="메모에 포함된 키워드 (대소문자 무시)")
    sub.add_argument("--tag", help="태그 (정확히 일치)")

    sub = command(commands, "update", "거래 수정 (바꿀 항목만 지정)", update)
    sub.add_argument("--id", required=True, help="거래 id")
    sub.add_argument("--date", help="YYYY-MM-DD")
    sub.add_argument("--type", help="income 또는 expense")
    sub.add_argument("--category", help="등록된 카테고리")
    sub.add_argument("--amount", help="양의 정수")
    sub.add_argument("--memo", help='메모 ("" 이면 비움)')
    sub.add_argument("--tags", help='쉼표로 구분 ("" 이면 비움)')

    sub = command(commands, "delete", "거래 삭제", delete)
    sub.add_argument("--id", required=True, help="거래 id")

    sub = command(commands, "summary", "월별 요약", summary)
    sub.add_argument("--month", required=True, help="YYYY-MM")
    sub.add_argument(
        "--top", default=DEFAULT_TOP, help=f"지출 상위 개수 (기본: {DEFAULT_TOP})"
    )

    budget = command(commands, "budget", "월 예산 설정/조회")
    actions = budget.add_subparsers(title="동작", required=True, metavar="<action>")
    sub = command(actions, "set", "예산 저장", budget_set)
    sub.add_argument("--month", required=True, help="YYYY-MM")
    sub.add_argument("--amount", required=True, help="양의 정수")
    sub = command(actions, "show", "예산 조회", budget_show)
    sub.add_argument("--month", required=True, help="YYYY-MM")

    sub = command(commands, "export", "CSV로 내보내기", export)
    sub.add_argument("--out", required=True, help="만들 CSV 파일")
    sub.add_argument("--month", help="YYYY-MM")
    _add_period(sub)

    sub = command(commands, "import", "CSV에서 가져오기", import_transactions)
    sub.add_argument(
        "--from", dest="source", required=True, help="읽을 CSV 파일 (UTF-8)"
    )

    command(commands, "backup", "데이터 파일 백업 (zip)", backup)

    category = command(commands, "category", "카테고리 관리")
    actions = category.add_subparsers(title="동작", required=True, metavar="<action>")
    command(actions, "list", "카테고리 목록", category_list)
    for name, help_text, handler in (
        ("add", "카테고리 추가", category_add),
        ("remove", "카테고리 삭제", category_remove),
    ):
        sub = command(actions, name, help_text, handler)
        sub.add_argument("--name", help="카테고리 이름 (생략하면 대화형)")

    return parser


def _configure_logging(data_dir: Path) -> None:
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(data_dir / "app.log", encoding="utf-8")
    except OSError:
        # 로그를 못 써도 명령은 진행한다. 폴더 문제는 App에서 다시 드러난다.
        logger.addHandler(logging.NullHandler())
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)


@handle_errors
def run(args: argparse.Namespace) -> int:
    data_dir = Path(getattr(args, "data_dir", DEFAULT_DATA_DIR))
    _configure_logging(data_dir)
    return args.handler(App(data_dir), args)


def main(argv: list[str] | None = None) -> int:
    return run(build_parser().parse_args(argv))
