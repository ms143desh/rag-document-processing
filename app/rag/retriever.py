"""Retrieval: dense vector search, optionally fused with BM25 keyword search (RRF) and reranked.

hybrid + flashrank (default):  dense top-N  +  BM25 top-N  -> reciprocal rank fusion -> cross-encoder rerank
                               -> score = RERANK_WEIGHT * rerank + (1 - RERANK_WEIGHT) * normalised fused score
                                  (cross-encoders under-score tables/numbers; the fused signal keeps them)
                               -> keep score >= RERANK_MIN_SCORE -> top-k
dense, no reranker:            cosine similarity (+ optional MMR) with RELEVANCE_SCORE_THRESHOLD
"""

import logging
import re
from dataclasses import dataclass

from langchain_core.documents import Document

from app.config import Settings
from app.ingestion.splitter import strip_header
from app.rag.keyword_index import KeywordIndex
from app.rag.reranker import Reranker
from app.rag.vector_store import VectorStore
from app.schemas.api import SearchHit

logger = logging.getLogger(__name__)


@dataclass
class _Candidate:
    doc: Document
    rrf: float = 0.0
    dense: float | None = None
    keyword: float | None = None
    rerank: float | None = None
    blended: float = 0.0


class Retriever:
    def __init__(self, store: VectorStore, settings: Settings, reranker: Reranker | None = None):
        self.store = store
        self.settings = settings
        self.reranker = reranker
        self.keyword_index = KeywordIndex(store)

    @staticmethod
    def _rerank_text(doc: Document) -> str:
        title = re.sub(r"[_-]+", " ", (doc.metadata.get("filename") or "").rsplit(".", 1)[0])
        context = " | ".join(p for p in (title, doc.metadata.get("section") or "") if p)
        return f"{context}\n{strip_header(doc.page_content)}"

    def search(
        self,
        query: str,
        top_k: int | None = None,
        document_ids: list[str] | None = None,
        apply_threshold: bool = True,
    ) -> list[SearchHit]:
        s = self.settings
        k = top_k or s.retrieval_top_k
        hybrid = s.retrieval_mode == "hybrid"
        pool_size = max(s.rerank_candidates, k) if self.reranker else k
        fetch = max(s.retrieval_fetch_k, pool_size)

        candidates: dict[str, _Candidate] = {}

        def add(results: list[tuple[Document, float]], field: str) -> None:
            for rank, (doc, score) in enumerate(results):
                cand = candidates.setdefault(doc.metadata["chunk_id"], _Candidate(doc))
                setattr(cand, field, score)
                cand.rrf += 1.0 / (s.rrf_k + rank + 1)

        use_mmr = s.retrieval_use_mmr and not hybrid and self.reranker is None
        dense_k = fetch if (hybrid or self.reranker) else k
        add(self.store.search(query, k=dense_k, document_ids=document_ids, fetch_k=fetch, use_mmr=use_mmr), "dense")
        if hybrid:
            add(self.keyword_index.search(query, k=fetch, document_ids=document_ids), "keyword")
        ordered = sorted(candidates.values(), key=lambda c: c.rrf, reverse=True)

        threshold = s.effective_relevance_threshold
        final: list[tuple[_Candidate, float]]
        if self.reranker and ordered:
            pool = ordered[:pool_size]
            try:
                scores = self.reranker.score(query, [self._rerank_text(c.doc) for c in pool])
                top_rrf = max(c.rrf for c in pool)
                for cand, score in zip(pool, scores, strict=True):
                    cand.rerank = score
                    cand.blended = s.rerank_weight * score + (1 - s.rerank_weight) * cand.rrf / top_rrf
                pool.sort(key=lambda c: c.blended, reverse=True)
                final = [
                    (c, c.blended)
                    for c in pool
                    if not apply_threshold
                    or (c.blended >= s.rerank_min_score and self._passes_gate(c, hybrid, threshold))
                ]
            except Exception as e:  # reranker unavailable (e.g. model download failed): degrade gracefully
                logger.warning("Reranker failed (%s); falling back to fused ranking", type(e).__name__)
                final = self._unreranked(ordered, hybrid, threshold, apply_threshold)
        else:
            final = self._unreranked(ordered, hybrid, threshold, apply_threshold)

        return [
            SearchHit(
                content=strip_header(c.doc.page_content),
                score=round(score, 4),
                document_id=c.doc.metadata["document_id"],
                filename=c.doc.metadata["filename"],
                page=int(c.doc.metadata["page"]),
                chunk_id=c.doc.metadata["chunk_id"],
                section=c.doc.metadata.get("section") or "",
                chunk_type=c.doc.metadata.get("chunk_type") or "text",
                dense_score=None if c.dense is None else round(c.dense, 4),
                keyword_score=None if c.keyword is None else round(c.keyword, 4),
                rerank_score=None if c.rerank is None else round(c.rerank, 4),
            )
            for c, score in final[:k]
        ]

    @staticmethod
    def _passes_gate(c: _Candidate, hybrid: bool, threshold: float) -> bool:
        """Semantically close (dense >= threshold) or, in hybrid mode, an exact keyword match."""
        return (c.dense is not None and c.dense >= threshold) or (hybrid and c.keyword is not None)

    def _unreranked(
        self, ordered: list[_Candidate], hybrid: bool, threshold: float, apply_threshold: bool
    ) -> list[tuple[_Candidate, float]]:
        if not hybrid:
            ordered = sorted(ordered, key=lambda c: c.dense or 0.0, reverse=True)
        score = (lambda c: c.rrf) if hybrid else (lambda c: c.dense or 0.0)
        return [(c, score(c)) for c in ordered if not apply_threshold or self._passes_gate(c, hybrid, threshold)]
