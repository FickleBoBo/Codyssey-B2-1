"""문자열 입력을 검증된 값으로 바꾼다. 실패하면 ValidationError."""

import re
import unicodedata
from datetime import date

from .errors import ValidationError

TYPES: tuple[str, ...] = ("income", "expense")
MAX_AMOUNT_DIGITS = 15
MAX_NAME_LENGTH = 30
ID_PREFIX = "TX-"

_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_MONTH = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")
_DIGITS = re.compile(r"[0-9]+")
_ID = re.compile(r"TX-([0-9]{6,})")


def parse_text(value: str) -> str:
    """앞뒤 공백을 제거하고, UTF-8로 저장할 수 없는 문자를 거른다."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValidationError(
            "읽을 수 없는 문자가 있습니다.", "터미널 인코딩을 UTF-8로 맞춰 주세요."
        ) from None
    return value.strip()


def parse_date(value: str) -> str:
    text = value.strip()
    if _DATE.fullmatch(text):
        try:
            date.fromisoformat(text)
            return text
        except ValueError:
            pass
    raise ValidationError(
        "날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", "예: 2024-01-15"
    )


def parse_month(value: str) -> str:
    text = value.strip()
    if _MONTH.fullmatch(text) and not text.startswith("0000"):
        return text
    raise ValidationError("월 형식이 올바르지 않습니다 (YYYY-MM).", "예: 2024-01")


def _positive(value: str, subject: str, example: str) -> int:
    text = value.strip()
    if len(text) <= MAX_AMOUNT_DIGITS and _DIGITS.fullmatch(text) and int(text) > 0:
        return int(text)
    raise ValidationError(
        f"{subject} 1 이상의 정수여야 합니다.",
        f"숫자만 입력해 주세요 (최대 {MAX_AMOUNT_DIGITS}자리). 예: {example}",
    )


def parse_amount(value: str) -> int:
    return _positive(value, "금액은", "15000")


def parse_count(value: str) -> int:
    """--limit, --top 값."""
    return _positive(value, "개수는", "10")


def parse_type(value: str) -> str:
    text = value.strip()
    if text in TYPES:
        return text
    raise ValidationError("타입은 income 또는 expense여야 합니다.", "예: expense")


def parse_name(value: str) -> str:
    """카테고리 이름."""
    text = parse_text(value)
    if not text:
        raise ValidationError("카테고리 이름이 비어 있습니다.", "예: food")
    if len(text) > MAX_NAME_LENGTH or any(
        unicodedata.category(char).startswith("C") for char in text
    ):
        raise ValidationError(
            "카테고리 이름에 사용할 수 없는 값입니다.",
            f"제어 문자 없이 {MAX_NAME_LENGTH}자 이내로 입력해 주세요.",
        )
    return text


def parse_tags(value: str) -> tuple[str, ...]:
    """쉼표로 나눈 뒤 빈 값과 중복을 제거한다. 입력 순서는 유지한다."""
    parts = (part.strip() for part in parse_text(value).split(","))
    return tuple(dict.fromkeys(part for part in parts if part))


def parse_id(value: str) -> str:
    text = value.strip().upper()
    if _ID.fullmatch(text):
        return text
    raise ValidationError("id 형식이 올바르지 않습니다.", "예: TX-000012")


def format_id(number: int) -> str:
    return f"{ID_PREFIX}{number:06d}"


def id_number(transaction_id: str) -> int:
    return int(transaction_id.removeprefix(ID_PREFIX))


def check_range(date_from: str | None, date_to: str | None) -> None:
    if date_from and date_to and date_from > date_to:
        raise ValidationError(
            "시작 날짜가 종료 날짜보다 늦습니다.", "--from <= --to 로 지정해 주세요."
        )
