"""데이터 파일을 타임스탬프가 붙은 zip 하나로 묶는다."""

import zipfile
from datetime import datetime
from pathlib import Path

from ..storage import jsonl

DATA_FILES: tuple[str, ...] = (
    "transactions.jsonl",
    "categories.jsonl",
    "budgets.jsonl",
    "meta.json",
)


def create_backup(data_dir: Path, now: datetime) -> Path:
    """<data_dir>/backups/backup-YYYYMMDD-HHMMSS.zip. 기존 백업은 덮지 않는다."""
    folder = data_dir / "backups"
    stem = f"backup-{now:%Y%m%d-%H%M%S}"
    path = folder / f"{stem}.zip"
    number = 2
    while path.exists():
        path = folder / f"{stem}-{number}.zip"
        number += 1
    with jsonl.atomic_write(path, "wb") as file:
        with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in DATA_FILES:
                if (data_dir / name).exists():
                    archive.write(data_dir / name, name)
    return path
