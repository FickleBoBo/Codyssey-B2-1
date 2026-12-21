"""JSONL 파일 입출력. 업무 규칙은 모른다."""

import json
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from ..errors import AppError

Record = dict[str, Any]


def read_jsonl(path: Path) -> Iterator[Record]:
    """한 줄씩 읽어 넘긴다. 파일이 없으면 아무것도 넘기지 않는다."""
    if not path.exists():
        return
    with path.open(encoding="utf-8") as file:
        for number, line in enumerate(file, 1):  # 파일 객체는 한 줄씩 읽어 준다.
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                raise AppError(
                    f"손상된 데이터가 있습니다: {path} {number}번째 줄",
                    "해당 줄을 직접 고치거나 삭제한 뒤 다시 실행해 주세요.",
                ) from None
            yield record


def write_jsonl(path: Path, records: Iterable[Record]) -> None:
    """임시 파일에 다 쓴 뒤 원본과 교체한다.

    원본에 바로 쓰지 않으므로 도중에 실패해도 원본은 그대로다.
    records가 원본을 읽는 제너레이터여도 안전하다.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    with temp.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
    temp.replace(path)
