import logging
import time

import numpy as np
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores.utils import maximal_marginal_relevance
from pymongo import MongoClient, ReplaceOne
from pymongo.errors import PyMongoError
from pymongo.operations import SearchIndexModel

from app.rag.vector_store import BATCH_SIZE, VectorStore

logger = logging.getLogger(__name__)

METADATA_FIELDS = ("document_id", "filename", "page", "chunk_index", "chunk_id", "section", "chunk_type")
POLL_SECONDS = 1.0


class MongoDBVectorStore(VectorStore):
    """MongoDB Atlas Vector Search ($vectorSearch) backend.

    Works with MongoDB Atlas and with the `mongodb/mongodb-atlas-local` image (bundled in docker-compose).
    Each chunk is one document: `_id` = chunk id, `text`, `embedding` and the chunk metadata fields.
    The vector index is created lazily on first insert, because its dimension comes from the embedding model.
    """

    name = "mongodb"

    def __init__(
        self,
        uri: str,
        database: str,
        collection: str,
        index_name: str,
        embeddings: Embeddings,
        index_timeout_seconds: int = 120,
    ):
        self.embeddings = embeddings
        self.index_name = index_name
        self.index_timeout_seconds = index_timeout_seconds
        self.client: MongoClient = MongoClient(uri, serverSelectionTimeoutMS=10_000, appname="rag-document-processing")
        self.client.admin.command("ping")
        db = self.client[database]
        if collection not in db.list_collection_names():
            db.create_collection(collection)
        self.collection = db[collection]
        self.collection.create_index("document_id")
        logger.info("Connected to MongoDB vector store %s.%s (index %s)", database, collection, index_name)
        # Chunks exist but the vector index is missing (e.g. index storage was reset): recreate it from the data.
        if self._index() is None and (sample := self.collection.find_one({}, {"embedding": 1})):
            logger.info("Vector index '%s' is missing for existing chunks; recreating it", index_name)
            self._ensure_index(len(sample["embedding"]))

    def _index(self) -> dict | None:
        return next(iter(self.collection.list_search_indexes(self.index_name)), None)

    def _wait(self, condition, what: str) -> None:
        deadline = time.monotonic() + self.index_timeout_seconds
        while not condition():
            if time.monotonic() > deadline:
                raise RuntimeError(f"Timed out after {self.index_timeout_seconds}s waiting for {what}")
            time.sleep(POLL_SECONDS)

    def _ensure_index(self, dimensions: int) -> None:
        index = self._index()
        if index is None:
            logger.info("Creating vector search index '%s' (%d dimensions)", self.index_name, dimensions)
            definition = {
                "fields": [
                    {"type": "vector", "path": "embedding", "numDimensions": dimensions, "similarity": "cosine"},
                    {"type": "filter", "path": "document_id"},
                ]
            }
            self.collection.create_search_index(
                SearchIndexModel(definition=definition, name=self.index_name, type="vectorSearch")
            )
        else:
            fields = (index.get("latestDefinition") or index.get("definition") or {}).get("fields", [])
            existing = next((f.get("numDimensions") for f in fields if f.get("type") == "vector"), dimensions)
            if existing != dimensions:
                raise RuntimeError(
                    f"MongoDB index '{self.index_name}' expects {existing}-dimensional vectors but the embedding "
                    f"model produces {dimensions}. Drop the collection/index or use a new MONGODB_COLLECTION."
                )
        self._wait(lambda: bool((self._index() or {}).get("queryable")), f"index '{self.index_name}' to be queryable")

    def add(self, chunks: list[Document]) -> None:
        if not chunks:
            return
        vectors: list[list[float]] = []
        for start in range(0, len(chunks), BATCH_SIZE):
            batch = chunks[start : start + BATCH_SIZE]
            batch_vectors = self.embeddings.embed_documents([c.page_content for c in batch])
            if not vectors:
                self._ensure_index(len(batch_vectors[0]))
            vectors.extend(batch_vectors)
            self.collection.bulk_write(
                [
                    ReplaceOne(
                        {"_id": c.metadata["chunk_id"]},
                        {"text": c.page_content, "embedding": v, **{f: c.metadata[f] for f in METADATA_FIELDS}},
                        upsert=True,
                    )
                    for c, v in zip(batch, batch_vectors, strict=True)
                ],
                ordered=False,
            )
        self.version += 1
        # Atlas Search indexes are eventually consistent: wait until the new chunks are searchable.
        document_id = chunks[0].metadata["document_id"]
        self._wait(
            lambda: bool(self._query(vectors[0], 1, [document_id], 10, False)),
            f"document '{document_id}' to be indexed",
        )

    def _query(
        self, vector: list[float], limit: int, document_ids: list[str] | None, candidates: int, with_vectors: bool
    ) -> list[dict]:
        stage = {
            "index": self.index_name,
            "path": "embedding",
            "queryVector": vector,
            "numCandidates": max(candidates, limit),
            "limit": limit,
        }
        if document_ids:
            stage["filter"] = {"document_id": {"$in": document_ids}}
        pipeline = [{"$vectorSearch": stage}, {"$set": {"_score": {"$meta": "vectorSearchScore"}}}]
        if not with_vectors:
            pipeline.append({"$project": {"embedding": 0}})
        try:
            return list(self.collection.aggregate(pipeline))
        except PyMongoError as e:
            if self._index() is None:  # nothing ingested yet -> no index -> no results
                return []
            raise RuntimeError(f"MongoDB vector search failed: {e}") from e

    def search(
        self,
        query: str,
        k: int,
        document_ids: list[str] | None = None,
        fetch_k: int = 20,
        use_mmr: bool = False,
    ) -> list[tuple[Document, float]]:
        vector = self.embeddings.embed_query(query)
        limit = max(k, fetch_k) if use_mmr else k
        rows = self._query(vector, limit, document_ids, candidates=max(limit * 10, 100), with_vectors=use_mmr)

        def to_result(row: dict) -> tuple[Document, float]:
            doc = Document(page_content=row["text"], metadata={f: row.get(f) for f in METADATA_FIELDS})
            return doc, 2.0 * row["_score"] - 1.0  # Atlas cosine score is (1 + cos) / 2 -> map back to cos

        if not use_mmr or len(rows) <= k:
            return [to_result(r) for r in rows[:k]]
        selected = maximal_marginal_relevance(np.array(vector), [r["embedding"] for r in rows], lambda_mult=0.5, k=k)
        return sorted((to_result(rows[i]) for i in selected), key=lambda r: r[1], reverse=True)

    def all_chunks(self) -> list[Document]:
        return [
            Document(page_content=row["text"], metadata={f: row.get(f) for f in METADATA_FIELDS})
            for row in self.collection.find({}, {"embedding": 0})
        ]

    def count(self, document_id: str) -> int:
        return self.collection.count_documents({"document_id": document_id})

    def delete_document(self, document_id: str) -> int:
        deleted = self.collection.delete_many({"document_id": document_id}).deleted_count
        if deleted:
            self.version += 1
        return deleted
