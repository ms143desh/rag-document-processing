"""In-memory BM25 keyword index over all stored chunks (backend-agnostic: works for Chroma and MongoDB).

Rebuilt lazily whenever the vector store's `version` changes. Exact identifiers (invoice numbers, codes,
amounts) and rare terms are where BM25 beats dense embeddings.
"""

import re
import threading

from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

from app.rag.vector_store import VectorStore

STOPWORDS = frozenset(
    "a an and are as at be by for from has have in is it its of on or that the this to was were will with what "
    "which who whom how when where why do does did can could should would i we you they he she our your their "
    "me my us them there than then so if not no yes any all each per".split()
)
TOKEN = re.compile(r"[a-z0-9]+(?:[-./][a-z0-9]+)*")


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for tok in TOKEN.findall(text.lower()):
        parts = re.split(r"[-./]", tok)
        candidates = [tok, *parts] if len(parts) > 1 else [tok]
        for t in candidates:
            if t in STOPWORDS or (len(t) == 1 and not t.isdigit()):
                continue
            plural = len(t) > 3 and t.endswith("s") and not t.endswith(("ss", "us", "is"))
            tokens.append(t[:-1] if plural else t)
    return tokens


class KeywordIndex:
    def __init__(self, store: VectorStore):
        self.store = store
        self._version = -1
        self._chunks: list[Document] = []
        self._bm25: BM25Okapi | None = None
        self._lock = threading.Lock()

    def _ensure(self) -> None:
        if self._version == self.store.version and self._version != -1:
            return
        with self._lock:
            version = self.store.version
            chunks = self.store.all_chunks()
            corpus = [tokenize(c.page_content) for c in chunks]
            self._bm25 = BM25Okapi(corpus) if chunks and any(corpus) else None
            self._chunks = chunks
            self._version = version

    def search(self, query: str, k: int, document_ids: list[str] | None = None) -> list[tuple[Document, float]]:
        self._ensure()
        terms = tokenize(query)
        if self._bm25 is None or not terms:
            return []
        scores = self._bm25.get_scores(terms)
        allowed = set(document_ids) if document_ids else None
        ranked = sorted(
            (
                (chunk, float(score))
                for chunk, score in zip(self._chunks, scores, strict=True)
                if score > 0 and (allowed is None or chunk.metadata.get("document_id") in allowed)
            ),
            key=lambda r: r[1],
            reverse=True,
        )
        return ranked[:k]
