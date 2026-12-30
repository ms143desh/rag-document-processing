import json
import os
import threading
from pathlib import Path

from app.schemas.api import DocumentRecord


class DocumentRegistry:
    """Single-process JSON-file registry of document metadata (sufficient for the PoC)."""

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._records: dict[str, DocumentRecord] = {}
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8") or "{}")
            self._records = {k: DocumentRecord.model_validate(v) for k, v in raw.items()}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({k: v.model_dump(mode="json") for k, v in self._records.items()}, indent=2), encoding="utf-8"
        )
        os.replace(tmp, self.path)

    def add(self, record: DocumentRecord) -> None:
        with self._lock:
            self._records[record.document_id] = record
            self._save()

    def get(self, document_id: str) -> DocumentRecord | None:
        return self._records.get(document_id)

    def find_by_sha256(self, sha256: str) -> DocumentRecord | None:
        return next((r for r in self._records.values() if r.sha256 == sha256), None)

    def list_all(self) -> list[DocumentRecord]:
        return sorted(self._records.values(), key=lambda r: r.created_at)

    def delete(self, document_id: str) -> DocumentRecord | None:
        with self._lock:
            record = self._records.pop(document_id, None)
            if record:
                self._save()
            return record
