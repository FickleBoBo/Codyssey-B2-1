"""콘솔 출력 형식."""

from ..domain.models import MonthlySummary, Transaction


def clean(text: str) -> str:
    """줄바꿈, 탭, 터미널 제어 문자를 공백으로 바꿔 한 줄로 만든다."""
    return "".join(char if char.isprintable() else " " for char in text)


def format_transaction(tx: Transaction) -> str:
    memo = clean(tx.memo)
    if tx.tags:
        tags = " ".join(f"#{clean(tag)}" for tag in tx.tags)
        memo = f"{memo} {tags}".lstrip()
    columns = [tx.id, tx.date, tx.type, tx.category, str(tx.amount), memo]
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
