import logging
import time
from typing import Literal

from pydantic import BaseModel, Field

from app.config import Settings
from app.llm.factory import LLMClient
from app.llm.prompts import NOT_FOUND_ANSWER, PROMPT_VERSION, QA_PROMPT, QUERY_REWRITE_PROMPT
from app.rag.retriever import Retriever
from app.schemas.api import Citation, QueryResponse, SearchHit

logger = logging.getLogger(__name__)


class LLMCitation(BaseModel):
    source_id: str = Field(description="Source id from the context, e.g. S1")
    quote: str = Field(description="Short verbatim supporting quote from that source, max 30 words")


class QAResult(BaseModel):
    """Grounded answer to the user's question."""

    answer: str = Field(description="The answer, with [S#] citation markers")
    answer_found: bool = Field(description="False if the context does not contain the answer")
    confidence: Literal["high", "medium", "low"] = Field(description="Confidence in the answer")
    citations: list[LLMCitation] = Field(default_factory=list, description="Supporting citations")


def format_context(hits: list[SearchHit]) -> tuple[str, dict[str, SearchHit]]:
    by_id = {f"S{i}": hit for i, hit in enumerate(hits, start=1)}

    def label(hit: SearchHit) -> str:
        return f"file: {hit.filename}, page: {hit.page}" + (f", section: {hit.section}" if hit.section else "")

    context = "\n\n".join(f"[{sid}] ({label(hit)})\n{hit.content}" for sid, hit in by_id.items())
    return context, by_id


class QAService:
    def __init__(self, retriever: Retriever, llm: LLMClient, settings: Settings):
        self.retriever = retriever
        self.llm = llm
        self.settings = settings

    def _search_query(self, question: str) -> str:
        if not self.settings.query_rewrite:
            return question
        rewritten = self.llm.text(QUERY_REWRITE_PROMPT.format_messages(question=question)).strip()
        return rewritten or question

    def answer(self, question: str, document_ids: list[str] | None = None, top_k: int | None = None) -> QueryResponse:
        return self.answer_with_context(question, document_ids, top_k)[0]

    def answer_with_context(
        self, question: str, document_ids: list[str] | None = None, top_k: int | None = None
    ) -> tuple[QueryResponse, list[SearchHit]]:
        """Answer plus the retrieved passages that were given to the model (used by the eval harness)."""
        started = time.perf_counter()
        hits = self.retriever.search(self._search_query(question), top_k=top_k, document_ids=document_ids)
        retrieval_ms = int((time.perf_counter() - started) * 1000)

        def response(result: QAResult, citations: list[Citation], warnings: list[str]) -> QueryResponse:
            return QueryResponse(
                question=question,
                answer=result.answer,
                answer_found=result.answer_found,
                confidence=result.confidence,
                citations=citations,
                warnings=warnings,
                model=self.llm.label,
                latency_ms=int((time.perf_counter() - started) * 1000),
                retrieval_ms=retrieval_ms,
            )

        if not hits:
            logger.info("No relevant context found; skipping LLM call")
            not_found = QAResult(answer=NOT_FOUND_ANSWER, answer_found=False, confidence="low")
            return response(not_found, [], ["No document passages passed the relevance threshold."]), hits

        context, by_id = format_context(hits)
        result = self.llm.structured(QA_PROMPT.format_messages(context=context, question=question), QAResult)

        warnings: list[str] = []
        valid = [c for c in result.citations if c.source_id in by_id]
        if len(valid) < len(result.citations):
            warnings.append("Discarded citations referring to unknown sources.")
        if result.answer_found and not valid:
            result.confidence = "low"
            warnings.append("Answer has no valid citations; treat with caution.")
        citations = [
            Citation(
                source_id=c.source_id,
                document_id=by_id[c.source_id].document_id,
                filename=by_id[c.source_id].filename,
                page=by_id[c.source_id].page,
                quote=c.quote,
                section=by_id[c.source_id].section,
                chunk_id=by_id[c.source_id].chunk_id,
            )
            for c in valid
        ]
        logger.info("Answered question (prompt %s, %d hits, %d citations)", PROMPT_VERSION, len(hits), len(citations))
        return response(result, citations, warnings), hits
