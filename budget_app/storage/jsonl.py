"""JSONL 파일 입출력. 업무 규칙은 모른다."""

import json
import os
import tempfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO, Any

from ..errors import CorruptDataError

Record = dict[str, Any]


def corrupt(path: Path, content: str, reason: str) -> CorruptDataError:
    preview = content if len(content) <= 80 else content[:80] + "..."
    return CorruptDataError(
        f"손상된 데이터가 있습니다 ({reason}): {path}: {preview!r}",
        "해당 줄을 직접 고치거나 백업에서 복구한 뒤 다시 실행해 주세요.",
    )


def _parse(path: Path, raw: bytes) -> Record:
    try:
        record = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise corrupt(path, raw.decode("utf-8", "replace"), "JSON 아님") from None
    if not isinstance(record, dict):
        raise corrupt(path, raw.decode("utf-8"), "객체 아님")
    return record


def read_jsonl(path: Path) -> Iterator[Record]:
    """한 줄씩 읽어 넘긴다. 파일이 없으면 아무것도 넘기지 않는다."""
    if not path.exists():
        return
    with path.open("rb") as file:
        for line in file:  # 파일 객체는 한 줄씩 읽어 준다.
            if line.strip():
                yield _parse(path, line.rstrip(b"\r\n"))


@contextmanager
def atomic_write(path: Path, mode: str = "w") -> Iterator[IO[Any]]:
    """같은 폴더의 임시 파일에 쓴 뒤 os.replace로 교체한다.

    블록 안에서 예외가 나면 원본은 그대로이고 임시 파일만 지운다.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    # descriptor는 열린 임시 파일의 번호다. open()에 경로 대신 넘길 수 있다.
    descriptor, temp_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temp = Path(temp_name)
    temp.chmod(0o644)  # mkstemp는 본인만 읽을 수 있게 만든다.
    if "b" in mode:  # 바이너리(zip)는 인코딩 설정을 받지 않는다.
        text_options = {}
    else:
        text_options = {"encoding": "utf-8", "newline": ""}
    try:
        with open(descriptor, mode, **text_options) as file:
            yield file  # with 블록 안의 코드가 여기서 실행된다.
            file.flush()  # 파이썬 버퍼 -> 운영체제
            os.fsync(file.fileno())  # 운영체제 -> 디스크
        os.replace(temp, path)  # 원본과 한 번에 교체
    finally:
        temp.unlink(missing_ok=True)


def write_jsonl(path: Path, records: Iterable[Record]) -> None:
    with atomic_write(path) as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
