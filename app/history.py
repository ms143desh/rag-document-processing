"""Server-side Q&A history, stored in DATA_DIR so it is cleared together with documents and vectors."""

import json
import os
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from app.schemas.api import QueryResponse

MAX_ENTRIES = 500


class HistoryEntry(BaseModel):
    id: str
    created_at: datetime
    question: str
    document_ids: list[str] = Field(default_factory=list)
    response: QueryResponse


class HistoryStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._entries: list[HistoryEntry] = []
        if path.exists():
            self._entries = [HistoryEntry.model_validate(e) for e in json.loads(path.read_text() or "[]")]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps([e.model_dump(mode="json") for e in self._entries]))
        os.replace(tmp, self.path)

    def add(self, question: str, document_ids: list[str] | None, response: QueryResponse) -> HistoryEntry:
        entry = HistoryEntry(
            id=uuid.uuid4().hex[:12],
            created_at=datetime.now(UTC),
            question=question,
            document_ids=document_ids or [],
            response=response,
        )
        with self._lock:
            self._entries = [*self._entries, entry][-MAX_ENTRIES:]
            self._save()
        return entry

    def list(self, limit: int = 100) -> list[HistoryEntry]:
        return self._entries[-limit:]

    def delete(self, entry_id: str) -> bool:
        with self._lock:
            before = len(self._entries)
            self._entries = [e for e in self._entries if e.id != entry_id]
            if len(self._entries) != before:
                self._save()
            return len(self._entries) != before

    def clear(self) -> int:
        with self._lock:
            count = len(self._entries)
            self._entries = []
            self._save()
            return count


def data_store_id(data_dir: Path) -> str:
    """Stable id of the current data store; a new id after the data volume is purged lets clients drop stale state."""
    path = data_dir / "instance.json"
    if path.exists():
        return json.loads(path.read_text())["data_id"]
    data_dir.mkdir(parents=True, exist_ok=True)
    data_id = uuid.uuid4().hex
    path.write_text(json.dumps({"data_id": data_id, "created_at": datetime.now(UTC).isoformat()}))
    return data_id
