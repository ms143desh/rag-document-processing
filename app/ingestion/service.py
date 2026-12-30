import hashlib
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.config import Settings
from app.errors import BadRequestError, NotFoundError, PayloadTooLargeError
from app.ingestion.loaders import SUPPORTED_EXTENSIONS, LoadedDocument, load_file
from app.ingestion.registry import DocumentRegistry
from app.ingestion.splitter import chunk_blocks
from app.rag.vector_store import VectorStore
from app.schemas.api import DocumentInfo, DocumentRecord

logger = logging.getLogger(__name__)

DUPLICATE_WARNING = "Identical file was already ingested; returning the existing document."
REINDEX_WARNING = "Identical file was already ingested; its vectors were missing and it was re-indexed into {store}."


class DocumentService:
    def __init__(self, settings: Settings, registry: DocumentRegistry, store: VectorStore):
        self.settings = settings
        self.registry = registry
        self.store = store
        settings.uploads_dir.mkdir(parents=True, exist_ok=True)

    def _validate(self, filename: str, content: bytes) -> str:
        ext = Path(filename).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise BadRequestError(
                f"Unsupported file type '{ext or filename}'. Supported: {', '.join(SUPPORTED_EXTENSIONS)}"
            )
        if not content:
            raise BadRequestError(f"File '{filename}' is empty")
        if len(content) > self.settings.max_upload_bytes:
            raise PayloadTooLargeError(f"File '{filename}' exceeds the {self.settings.max_upload_mb} MB limit")
        if ext == ".pdf" and not content.lstrip()[:5].startswith(b"%PDF"):
            raise BadRequestError(f"File '{filename}' is not a valid PDF")
        return ext

    def ingest(self, filename: str, content: bytes, force: bool = False) -> DocumentInfo:
        filename = Path(filename or "upload").name
        ext = self._validate(filename, content)
        sha256 = hashlib.sha256(content).hexdigest()
        if not force and (existing := self.registry.find_by_sha256(sha256)):
            info = DocumentInfo.model_validate(existing.model_dump())
            if existing.chunks and self.store.count(existing.document_id) == 0:
                # e.g. VECTOR_STORE was switched: the file is known but its vectors are not in this store
                (self.settings.uploads_dir / existing.stored_filename).write_bytes(content)
                self._index(self.settings.uploads_dir / existing.stored_filename, existing.document_id, filename)
                logger.info("Re-indexed %s into the %s vector store", existing.document_id, self.store.name)
                info.warnings = [*info.warnings, REINDEX_WARNING.format(store=self.store.name)]
            else:
                info.warnings = [*info.warnings, DUPLICATE_WARNING]
            return info

        document_id = f"doc_{uuid.uuid4().hex[:12]}"
        stored_filename = f"{document_id}{ext}"
        path = self.settings.uploads_dir / stored_filename
        path.write_bytes(content)
        try:
            loaded, chunks = self._index(path, document_id, filename)
        except Exception:
            path.unlink(missing_ok=True)
            raise

        record = DocumentRecord(
            document_id=document_id,
            filename=filename,
            content_type=SUPPORTED_EXTENSIONS[ext],
            pages=loaded.page_count,
            chunks=len(chunks),
            sha256=sha256,
            created_at=datetime.now(UTC),
            warnings=loaded.warnings,
            stored_filename=stored_filename,
        )
        self.registry.add(record)
        logger.info("Ingested %s: %d pages, %d chunks", document_id, record.pages, record.chunks)
        return DocumentInfo.model_validate(record.model_dump())

    def _index(self, path: Path, document_id: str, filename: str) -> tuple[LoadedDocument, list]:
        try:
            loaded = load_file(path, document_id, filename)
            chunks = chunk_blocks(
                loaded.blocks, document_id, filename, self.settings.chunk_size, self.settings.chunk_overlap
            )
            self.store.add(chunks)
            return loaded, chunks
        except Exception:
            self.store.delete_document(document_id)
            raise

    def reindex(self, document_id: str) -> DocumentInfo:
        """Re-parse and re-chunk a stored file (e.g. after a chunking change) and replace its vectors."""
        record = self.get(document_id)
        path = self.settings.uploads_dir / record.stored_filename
        if not path.exists():
            raise NotFoundError(f"Stored file for document '{document_id}' is missing")
        self.store.delete_document(document_id)
        loaded, chunks = self._index(path, document_id, record.filename)
        record.pages, record.chunks, record.warnings = loaded.page_count, len(chunks), loaded.warnings
        self.registry.add(record)
        logger.info("Re-indexed %s: %d chunks", document_id, record.chunks)
        return DocumentInfo.model_validate(record.model_dump())

    def get(self, document_id: str) -> DocumentRecord:
        record = self.registry.get(document_id)
        if not record:
            raise NotFoundError(f"Document '{document_id}' not found")
        return record

    def list_all(self) -> list[DocumentRecord]:
        return self.registry.list_all()

    def ensure_exist(self, document_ids: list[str] | None) -> None:
        for document_id in document_ids or []:
            self.get(document_id)

    def load(self, document_id: str) -> tuple[DocumentRecord, LoadedDocument]:
        record = self.get(document_id)
        path = self.settings.uploads_dir / record.stored_filename
        if not path.exists():
            raise NotFoundError(f"Stored file for document '{document_id}' is missing")
        return record, load_file(path, document_id, record.filename)

    def delete(self, document_id: str) -> None:
        record = self.get(document_id)
        self.store.delete_document(document_id)
        (self.settings.uploads_dir / record.stored_filename).unlink(missing_ok=True)
        self.registry.delete(document_id)
        logger.info("Deleted %s", document_id)
