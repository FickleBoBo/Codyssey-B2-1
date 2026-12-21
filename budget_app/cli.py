"""명령행 해석, 입력, 출력. 각 명령은 서비스를 호출한다."""

import argparse
import logging
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn, TypeVar

from . import formatters, validators
from .decorators import (
    EXIT_OK,
    EXIT_USAGE,
    handle_errors,
    logged,
    logger,
    print_error,
)
from .errors import ValidationError
from .models import NewTransaction
from .repositories import BudgetStore, CategoryStore, TransactionRepository
from .services import CategoryService, TransactionService

DEFAULT_DATA_DIR = "data"
DEFAULT_LIMIT = "20"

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


@logged
def list_transactions(app: App, args: argparse.Namespace) -> int:
    limit = validators.parse_count(args.limit)
    width = formatters.category_width(app.categories.names())
    found = False
    for tx in app.transactions.list_recent(limit):
        print(formatters.format_transaction(tx, width))
        found = True
    if not found:
        print("거래가 없습니다.")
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
