from abc import ABC, abstractmethod

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from app.config import Settings

BATCH_SIZE = 64


class VectorStore(ABC):
    """Backend-agnostic vector store. Chunks carry `chunk_id`, `document_id`, `filename`, `page` metadata."""

    name: str
    embeddings: Embeddings
    version: int = 0  # bumped on every add/delete so derived indexes (BM25) know when to rebuild

    @abstractmethod
    def add(self, chunks: list[Document]) -> None: ...

    @abstractmethod
    def search(
        self,
        query: str,
        k: int,
        document_ids: list[str] | None = None,
        fetch_k: int = 20,
        use_mmr: bool = False,
    ) -> list[tuple[Document, float]]:
        """Return (chunk, relevance) pairs sorted by relevance; relevance is cosine similarity (1 = identical)."""

    @abstractmethod
    def all_chunks(self) -> list[Document]:
        """Every stored chunk (text + metadata), used to build the keyword index."""

    @abstractmethod
    def count(self, document_id: str) -> int: ...

    @abstractmethod
    def delete_document(self, document_id: str) -> int: ...


def create_vector_store(settings: Settings, embeddings: Embeddings) -> VectorStore:
    if settings.vector_store == "mongodb":
        from app.rag.mongodb_store import MongoDBVectorStore

        return MongoDBVectorStore(
            uri=settings.mongodb_uri,
            database=settings.mongodb_database,
            collection=settings.mongodb_collection,
            index_name=settings.mongodb_vector_index,
            embeddings=embeddings,
            index_timeout_seconds=settings.mongodb_index_timeout_seconds,
        )
    from app.rag.chroma_store import ChromaVectorStore

    return ChromaVectorStore(settings.chroma_dir, settings.chroma_collection, embeddings)
