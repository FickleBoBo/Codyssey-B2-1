"""명령행 옵션을 정의하고 해당 명령 함수를 실행한다."""

import argparse
import logging
import sys
from pathlib import Path
from typing import NoReturn

from ..decorators import EXIT_USAGE, handle_errors, logger, print_error
from . import commands

DEFAULT_DATA_DIR = "data"
DEFAULT_LIMIT = "20"
DEFAULT_TOP = "3"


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


def _add_command(
    group,
    common: argparse.ArgumentParser,
    name: str,
    help_text: str,
    handler=None,
) -> argparse.ArgumentParser:
    """하위 명령 하나를 등록한다. handler는 그 명령을 처리할 함수다."""
    parser = group.add_parser(
        name, help=help_text, description=help_text, parents=[common]
    )
    if handler:
        parser.set_defaults(handler=handler)
    return parser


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
    subparsers = parser.add_subparsers(title="명령", required=True, metavar="<command>")

    _add_command(subparsers, common, "add", "거래 추가 (대화형)", commands.add)

    sub = _add_command(
        subparsers, common, "list", "최신순 거래 목록", commands.list_transactions
    )
    sub.add_argument(
        "--limit", default=DEFAULT_LIMIT, help=f"출력 건수 (기본: {DEFAULT_LIMIT})"
    )

    sub = _add_command(
        subparsers, common, "search", "조건 검색 (최신순)", commands.search
    )
    _add_period(sub)
    sub.add_argument("--category", help="카테고리")
    sub.add_argument("--type", help="income 또는 expense")
    sub.add_argument("--q", help="메모에 포함된 키워드 (대소문자 무시)")
    sub.add_argument("--tag", help="태그 (정확히 일치)")

    sub = _add_command(
        subparsers, common, "update", "거래 수정 (바꿀 항목만 지정)", commands.update
    )
    sub.add_argument("--id", required=True, help="거래 id")
    sub.add_argument("--date", help="YYYY-MM-DD")
    sub.add_argument("--type", help="income 또는 expense")
    sub.add_argument("--category", help="등록된 카테고리")
    sub.add_argument("--amount", help="양의 정수")
    sub.add_argument("--memo", help='메모 ("" 이면 비움)')
    sub.add_argument("--tags", help='쉼표로 구분 ("" 이면 비움)')

    sub = _add_command(subparsers, common, "delete", "거래 삭제", commands.delete)
    sub.add_argument("--id", required=True, help="거래 id")

    sub = _add_command(subparsers, common, "summary", "월별 요약", commands.summary)
    sub.add_argument("--month", required=True, help="YYYY-MM")
    sub.add_argument(
        "--top", default=DEFAULT_TOP, help=f"지출 상위 개수 (기본: {DEFAULT_TOP})"
    )

    budget = _add_command(subparsers, common, "budget", "월 예산 설정/조회")
    actions = budget.add_subparsers(title="동작", required=True, metavar="<action>")
    sub = _add_command(actions, common, "set", "예산 저장", commands.budget_set)
    sub.add_argument("--month", required=True, help="YYYY-MM")
    sub.add_argument("--amount", required=True, help="양의 정수")
    sub = _add_command(actions, common, "show", "예산 조회", commands.budget_show)
    sub.add_argument("--month", required=True, help="YYYY-MM")

    sub = _add_command(subparsers, common, "export", "CSV로 내보내기", commands.export)
    sub.add_argument("--out", required=True, help="만들 CSV 파일")
    sub.add_argument("--month", help="YYYY-MM")
    _add_period(sub)

    sub = _add_command(
        subparsers, common, "import", "CSV에서 가져오기", commands.import_transactions
    )
    sub.add_argument(
        "--from", dest="source", required=True, help="읽을 CSV 파일 (UTF-8)"
    )

    _add_command(
        subparsers, common, "backup", "데이터 파일 백업 (zip)", commands.backup
    )

    category = _add_command(subparsers, common, "category", "카테고리 관리")
    actions = category.add_subparsers(title="동작", required=True, metavar="<action>")
    _add_command(actions, common, "list", "카테고리 목록", commands.category_list)
    for name, help_text, handler in (
        ("add", "카테고리 추가", commands.category_add),
        ("remove", "카테고리 삭제", commands.category_remove),
    ):
        sub = _add_command(actions, common, name, help_text, handler)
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
    return args.handler(commands.App(data_dir), args)


def main(argv: list[str] | None = None) -> int:
    return run(build_parser().parse_args(argv))
