"""콘솔 출력 형식. 한글처럼 폭이 2칸인 문자를 고려해 열을 맞춘다."""

import unicodedata
from collections.abc import Iterable

from .models import MonthlySummary, Transaction

AMOUNT_WIDTH = 10


def clean(text: str) -> str:
    """줄바꿈, 탭, 터미널 제어 문자를 공백으로 바꿔 한 줄로 만든다."""
    return "".join(
        " " if unicodedata.category(char) in ("Cc", "Cf", "Zl", "Zp") else char
        for char in text
    )


def display_width(text: str) -> int:
    return sum(
        0
        if unicodedata.combining(char)
        else 2
        if unicodedata.east_asian_width(char) in ("W", "F")
        else 1
        for char in text
    )


def pad(text: str, width: int) -> str:
    return text + " " * max(width - display_width(text), 0)


def category_width(names: Iterable[str]) -> int:
    """행을 모아 두지 않고 출력할 수 있도록 열 너비를 미리 정한다."""
    return max((display_width(name) for name in names), default=0)


def format_transaction(tx: Transaction, width: int) -> str:
    memo = clean(tx.memo)
    if tx.tags:
        tags = " ".join(f"#{clean(tag)}" for tag in tx.tags)
        memo = f"{memo} {tags}".lstrip()
    columns = [
        tx.id,
        tx.date,
        pad(tx.type, 7),
        pad(tx.category, width),
        f"{tx.amount:>{AMOUNT_WIDTH}}",
        memo,
    ]
    return " | ".join(columns).rstrip()


def _format_budget(summary: MonthlySummary) -> list[str]:
    if summary.budget is None:
        return []
    lines = [f"예산: {summary.budget}원 (사용률 {summary.budget_usage:.1f}%)"]
    if summary.over_budget:
        lines.append(f"[경고] 예산을 {summary.over_budget}원 초과했습니다.")
    return lines


def format_summary(summary: MonthlySummary) -> list[str]:
    if summary.count == 0:
        return [f"{summary.month}: 데이터 없음", *_format_budget(summary)]
    lines = [
        f"총 수입: {summary.income}원",
        f"총 지출: {summary.expense}원",
        f"잔액: {summary.balance}원",
    ]
    lines += [*_format_budget(summary), ""]
    if not summary.top_expenses:
        lines.append("지출 내역이 없습니다.")
        return lines
    lines.append(f"지출 TOP {len(summary.top_expenses)}")
    lines += [
        f"{rank}) {clean(name)} {amount}원"
        for rank, (name, amount) in enumerate(summary.top_expenses, 1)
    ]
    return lines
