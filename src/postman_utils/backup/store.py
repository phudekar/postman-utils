"""Local backup folder: one JSON file per collection plus a manifest of when each was saved."""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any

from rich.text import Text

from ..api import CollectionInfo, parse_timestamp

MANIFEST_NAME = "manifest.json"


class Status(Enum):
    MISSING = "missing"
    OUTDATED = "outdated"
    CURRENT = "up to date"


STATUS_STYLE = {
    Status.MISSING: ("● missing", "bold red"),
    Status.OUTDATED: ("● outdated", "yellow"),
    Status.CURRENT: ("● up to date", "green"),
}


def status_text(status: Status) -> Text:
    label, style = STATUS_STYLE[status]
    return Text(label, style=style)


@dataclass
class BackupRecord:
    uid: str
    name: str
    file: str
    backed_up_at: datetime
    # Postman's updatedAt at the time of backup; None for files found on disk without a manifest entry.
    source_updated_at: datetime | None


def compute_status(info: CollectionInfo, record: BackupRecord | None) -> Status:
    if record is None:
        return Status.MISSING
    reference = record.source_updated_at or record.backed_up_at
    return Status.OUTDATED if info.updated_at > reference else Status.CURRENT


def slugify(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()
    return slug[:80] or "collection"


def _atomic_write(path: Path, data: Any) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class BackupStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._lock = threading.Lock()
        self._records: dict[str, BackupRecord] = {}
        self.reload()

    @property
    def manifest_path(self) -> Path:
        return self.root / MANIFEST_NAME

    def reload(self) -> None:
        records: dict[str, BackupRecord] = {}
        if self.manifest_path.exists():
            raw = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            for uid, entry in raw.get("collections", {}).items():
                source = entry.get("source_updated_at")
                records[uid] = BackupRecord(
                    uid=uid,
                    name=entry["name"],
                    file=entry["file"],
                    backed_up_at=parse_timestamp(entry["backed_up_at"]),
                    source_updated_at=parse_timestamp(source) if source else None,
                )
        with self._lock:
            self._records = records

    def record_for(self, uid: str) -> BackupRecord | None:
        with self._lock:
            record = self._records.get(uid)
        if record and (self.root / record.file).exists():
            return record
        return self._discover(uid)

    def _discover(self, uid: str) -> BackupRecord | None:
        """Pick up backup files that exist on disk but aren't in the manifest (e.g. copied in by hand)."""
        if not self.root.is_dir():
            return None
        for path in self.root.glob(f"*--{uid}.json"):
            mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
            return BackupRecord(uid, path.stem.rsplit("--", 1)[0], path.name, mtime, None)
        return None

    def status(self, info: CollectionInfo) -> Status:
        return compute_status(info, self.record_for(info.uid))

    def save(self, info: CollectionInfo, collection: dict[str, Any]) -> BackupRecord:
        self.root.mkdir(parents=True, exist_ok=True)
        filename = f"{slugify(info.name)}--{info.uid}.json"
        _atomic_write(self.root / filename, collection)

        record = BackupRecord(info.uid, info.name, filename, datetime.now(UTC), info.updated_at)
        with self._lock:
            previous = self._records.get(info.uid)
            self._records[info.uid] = record
            self._write_manifest()
        # A renamed collection gets a new filename; drop the stale copy so there's one file per collection.
        if previous and previous.file != filename:
            (self.root / previous.file).unlink(missing_ok=True)
        return record

    def _write_manifest(self) -> None:
        _atomic_write(
            self.manifest_path,
            {
                "collections": {
                    uid: {
                        "name": r.name,
                        "file": r.file,
                        "backed_up_at": r.backed_up_at.isoformat(),
                        "source_updated_at": r.source_updated_at.isoformat() if r.source_updated_at else None,
                    }
                    for uid, r in sorted(self._records.items(), key=lambda kv: kv[1].name.lower())
                }
            },
        )
