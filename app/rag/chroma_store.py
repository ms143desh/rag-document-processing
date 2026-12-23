from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from app.rag.vector_store import BATCH_SIZE, VectorStore


def chroma_filter(document_ids: list[str] | None) -> dict | None:
    if not document_ids:
        return None
    return {"document_id": document_ids[0]} if len(document_ids) == 1 else {"document_id": {"$in": document_ids}}


class ChromaVectorStore(VectorStore):
    """Embedded, persistent Chroma collection using cosine distance."""

    name = "chroma"

    def __init__(self, persist_dir: Path, collection_name: str, embeddings: Embeddings):
        persist_dir.mkdir(parents=True, exist_ok=True)
        self.embeddings = embeddings
        client = chromadb.PersistentClient(path=str(persist_dir), settings=ChromaSettings(anonymized_telemetry=False))
        self._store = Chroma(
            collection_name=collection_name,
            embedding_function=embeddings,
            client=client,
            collection_configuration={"hnsw": {"space": "cosine"}},
        )

    def add(self, chunks: list[Document]) -> None:
        for start in range(0, len(chunks), BATCH_SIZE):
            batch = chunks[start : start + BATCH_SIZE]
            self._store.add_documents(batch, ids=[c.metadata["chunk_id"] for c in batch])
        self.version += 1

    def search(
        self,
        query: str,
        k: int,
        document_ids: list[str] | None = None,
        fetch_k: int = 20,
        use_mmr: bool = False,
    ) -> list[tuple[Document, float]]:
        """Return (chunk, relevance) pairs; relevance is cosine similarity (1 = identical)."""
        embedding = self.embeddings.embed_query(query)
        where = chroma_filter(document_ids)
        candidates = self._store.similarity_search_by_vector_with_relevance_scores(
            embedding, k=max(k, fetch_k) if use_mmr else k, filter=where
        )
        scored = [(doc, 1.0 - distance) for doc, distance in candidates]
        if not use_mmr or len(scored) <= k:
            return scored[:k]
        selected = self._store.max_marginal_relevance_search_by_vector(
            embedding, k=k, fetch_k=max(k, fetch_k), lambda_mult=0.5, filter=where
        )
        score_by_id = {doc.metadata["chunk_id"]: score for doc, score in scored}
        results = [(doc, score_by_id.get(doc.metadata["chunk_id"], 0.0)) for doc in selected]
        return sorted(results, key=lambda r: r[1], reverse=True)

    def all_chunks(self) -> list[Document]:
        data = self._store.get(include=["documents", "metadatas"])
        return [
            Document(page_content=t, metadata=m or {})
            for t, m in zip(data["documents"], data["metadatas"], strict=True)
        ]

    def count(self, document_id: str) -> int:
        return len(self._store.get(where={"document_id": document_id}, include=[])["ids"])

    def delete_document(self, document_id: str) -> int:
        ids = self._store.get(where={"document_id": document_id}, include=[])["ids"]
        if ids:
            self._store.delete(ids=ids)
            self.version += 1
        return len(ids)
