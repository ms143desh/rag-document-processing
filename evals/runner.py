"""Run the golden dataset through one or more retrieval configurations of the real pipeline (in-process)."""

import json
import logging
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from langchain_core.embeddings import Embeddings
from pydantic import BaseModel, Field

from app.config import Settings
from app.errors import LLMProviderError, LLMTimeoutError
from app.llm.factory import LLMClient, get_embeddings
from app.rag.qa import QAService
from app.rag.reranker import Reranker
from app.rag.retriever import Retriever
from app.services import Services, build_reranker, build_services
from evals.dataset import GoldenItem
from evals.judge import Judge
from evals.metrics import contains_all, first_relevant_rank, matched_evidence, mean, percentile

logger = logging.getLogger(__name__)

T = TypeVar("T")
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CORPUS = ROOT / "samples"
EXTRACTION_LABELS = ROOT / "tests" / "eval" / "extraction_labels.json"

# Named retrieval configurations that can be compared side by side.
CONFIGS: dict[str, dict[str, Any]] = {
    "hybrid": {"retrieval_mode": "hybrid", "reranker": "flashrank"},
    "hybrid-norerank": {"retrieval_mode": "hybrid", "reranker": "none"},
    "dense": {"retrieval_mode": "dense", "reranker": "none"},
}


class ItemResult(BaseModel):
    id: str
    category: str
    question: str
    answerable: bool
    answer: str = ""
    answer_found: bool = False
    error: str | None = None
    retrieved: list[dict] = Field(default_factory=list)
    citations: list[dict] = Field(default_factory=list)
    hit: bool | None = None
    reciprocal_rank: float | None = None
    context_recall: float | None = None
    citation_correct: bool | None = None
    citation_precision: float | None = None
    must_contain_ok: bool | None = None
    refusal_correct: bool | None = None
    faithfulness: float | None = None
    correctness: str | None = None
    correctness_score: float | None = None
    judge_reason: str | None = None
    unsupported_claims: list[str] = Field(default_factory=list)
    latency_ms: int | None = None
    retrieval_ms: int | None = None


class ConfigResult(BaseModel):
    name: str
    settings: dict[str, Any]
    summary: dict[str, Any]
    items: list[ItemResult]
    aborted: str | None = None


class QuotaExhausted(RuntimeError):
    """Provider daily quota is used up: stop the run instead of failing every remaining question."""


class CachedQueryEmbeddings(Embeddings):
    """Embeds each distinct query once per run (every config asks the same questions) - saves provider quota."""

    def __init__(self, inner: Embeddings):
        self.inner = inner
        self._cache: dict[str, list[float]] = {}

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        if text not in self._cache:
            self._cache[text] = self.inner.embed_query(text)
        return self._cache[text]


def with_retries(fn: Callable[[], T], attempts: int = 5, base_delay: float = 10.0) -> T:
    """Retry provider rate limits / overloads (free tiers) with exponential backoff."""
    for attempt in range(attempts):
        try:
            return fn()
        except (LLMProviderError, LLMTimeoutError) as e:
            if "daily quota" in (e.detail or ""):
                raise QuotaExhausted(e.detail) from e
            transient = isinstance(e, LLMTimeoutError) or any(
                m in (e.detail or "") for m in ("rate limit", "overloaded", "quota", "unreachable")
            )
            if not transient or attempt == attempts - 1:
                raise
            delay = base_delay * 2**attempt
            logger.warning("Transient provider error (%s); retrying in %.0fs", e.detail, delay)
            time.sleep(delay)
    raise AssertionError("unreachable")


def ingest_corpus(services: Services, corpus_dir: Path) -> dict[str, str]:
    ids = {}
    for path in sorted(corpus_dir.iterdir()):
        if path.suffix.lower() in {".pdf", ".md", ".txt"} and path.name != "README.md":
            info = with_retries(lambda p=path: services.documents.ingest(p.name, p.read_bytes()))
            ids[path.name] = info.document_id
    return ids


def evaluate_retrieval(item: GoldenItem, retriever: Retriever, top_k: int) -> ItemResult:
    """Retrieval metrics only (embeddings, no chat-model calls) - cheap enough for tuning chunking/retrieval."""
    result = ItemResult(id=item.id, category=item.category, question=item.question, answerable=item.answerable)
    started = time.perf_counter()
    hits = with_retries(lambda: retriever.search(item.question, top_k=top_k))
    result.retrieval_ms = int((time.perf_counter() - started) * 1000)
    result.retrieved = [
        {"filename": h.filename, "page": h.page, "section": h.section, "score": h.score, "chunk_id": h.chunk_id}
        for h in hits
    ]
    if item.answerable:
        contexts = [(h.filename, h.page, h.content) for h in hits]
        found = matched_evidence(contexts, item.evidence)
        rank = first_relevant_rank(contexts, item.evidence)
        result.hit = rank is not None
        result.reciprocal_rank = 1.0 / rank if rank else 0.0
        result.context_recall = sum(found) / len(found) if found else None
    return result


def evaluate_item(item: GoldenItem, qa: QAService, judge: Judge | None, top_k: int) -> ItemResult:
    result = ItemResult(id=item.id, category=item.category, question=item.question, answerable=item.answerable)
    try:
        response, hits = with_retries(lambda: qa.answer_with_context(item.question, top_k=top_k))
    except QuotaExhausted:
        raise
    except Exception as e:
        result.error = f"{type(e).__name__}: {getattr(e, 'detail', None) or e}"
        return result

    result.answer, result.answer_found = response.answer, response.answer_found
    result.latency_ms, result.retrieval_ms = response.latency_ms, response.retrieval_ms
    result.retrieved = [
        {"filename": h.filename, "page": h.page, "section": h.section, "score": h.score, "chunk_id": h.chunk_id}
        for h in hits
    ]
    result.citations = [c.model_dump(include={"source_id", "filename", "page", "section"}) for c in response.citations]
    contexts = [(h.filename, h.page, h.content) for h in hits]

    if not item.answerable:
        result.refusal_correct = not response.answer_found
        return result

    found = matched_evidence(contexts, item.evidence)
    rank = first_relevant_rank(contexts, item.evidence)
    result.hit = rank is not None
    result.reciprocal_rank = 1.0 / rank if rank else 0.0
    result.context_recall = sum(found) / len(found) if found else None
    result.must_contain_ok = response.answer_found and contains_all(response.answer, item.must_contain)

    by_chunk = {h.chunk_id: h for h in hits}
    cited = [by_chunk[c.chunk_id] for c in response.citations if c.chunk_id in by_chunk]
    if response.answer_found:
        relevant = [any(matched_evidence([(h.filename, h.page, h.content)], item.evidence)) for h in cited]
        result.citation_correct = any(relevant)
        result.citation_precision = sum(relevant) / len(relevant) if relevant else 0.0

    if judge is not None and response.answer_found:
        try:
            verdict = with_retries(
                lambda: judge.evaluate(item.question, item.reference_answer, response.answer, [h.content for h in hits])
            )
            result.faithfulness = round(verdict.faithfulness, 4)
            result.correctness, result.correctness_score = verdict.correctness, verdict.correctness_score
            result.judge_reason = verdict.reason
            result.unsupported_claims = [c.claim for c in verdict.claims if not c.supported]
        except QuotaExhausted:
            raise
        except Exception as e:
            result.error = f"judge failed: {type(e).__name__}: {getattr(e, 'detail', None) or e}"
    elif judge is not None:
        result.correctness, result.correctness_score = "incorrect", 0.0  # wrongly refused an answerable question
    return result


def summarize(items: list[ItemResult]) -> dict[str, Any]:
    answerable = [i for i in items if i.answerable and i.error is None]
    unanswerable = [i for i in items if not i.answerable and i.error is None]
    latencies = [i.latency_ms for i in items if i.latency_ms is not None]
    retrieval = [i.retrieval_ms for i in items if i.retrieval_ms is not None]
    by_category: dict[str, dict[str, Any]] = {}
    for cat in sorted({i.category for i in items}):
        group = [i for i in items if i.category == cat and i.error is None]
        by_category[cat] = {
            "n": len(group),
            "hit_rate": mean(float(i.hit) for i in group if i.hit is not None),
            "answer_accuracy": mean(float(i.must_contain_ok) for i in group if i.must_contain_ok is not None),
            "correctness": mean(i.correctness_score for i in group),
            "refusal_accuracy": mean(float(i.refusal_correct) for i in group if i.refusal_correct is not None),
        }
    return {
        "questions": len(items),
        "errors": sum(i.error is not None for i in items),
        "hit_rate": mean(float(i.hit) for i in answerable if i.hit is not None),
        "mrr": mean(i.reciprocal_rank for i in answerable),
        "context_recall": mean(i.context_recall for i in answerable),
        "citation_accuracy": mean(float(i.citation_correct) for i in answerable if i.citation_correct is not None),
        "citation_precision": mean(i.citation_precision for i in answerable),
        "answer_accuracy": mean(float(i.must_contain_ok) for i in answerable if i.must_contain_ok is not None),
        "false_refusal_rate": mean(float(not i.answer_found) for i in answerable if i.must_contain_ok is not None),
        "refusal_accuracy": mean(float(i.refusal_correct) for i in unanswerable if i.refusal_correct is not None),
        "faithfulness": mean(i.faithfulness for i in answerable),
        "correctness": mean(i.correctness_score for i in answerable),
        "latency_p50_ms": percentile(latencies, 50),
        "latency_p95_ms": percentile(latencies, 95),
        "retrieval_p50_ms": percentile(retrieval, 50),
        "retrieval_p95_ms": percentile(retrieval, 95),
        "by_category": by_category,
    }


def evaluate_extraction(services: Services, ids: dict[str, str]) -> dict[str, Any]:
    if not EXTRACTION_LABELS.exists():
        return {}
    labels = json.loads(EXTRACTION_LABELS.read_text())
    ok = total = 0
    mismatches = []
    for filename, spec in labels.items():
        if filename not in ids:
            continue
        data = with_retries(lambda f=filename, s=spec: services.extraction.extract(ids[f], s["schema_name"])).data
        for key, expected in spec["expected"].items():
            actual: Any = data
            for part in key.split("."):
                actual = actual.get(part) if isinstance(actual, dict) else None
            total += 1
            if isinstance(expected, float):
                match = isinstance(actual, int | float) and abs(actual - expected) < 0.01
            elif isinstance(expected, str) and isinstance(actual, str):
                match = expected.lower() in actual.lower()
            else:
                match = actual == expected
            ok += match
            if not match:
                mismatches.append({"file": filename, "field": key, "expected": expected, "actual": actual})
    return {"field_accuracy": round(ok / total, 4) if total else None, "fields": total, "mismatches": mismatches}


def run_evaluation(
    base_settings: Settings,
    items: list[GoldenItem],
    config_names: list[str],
    corpus_dir: Path = DEFAULT_CORPUS,
    use_judge: bool = True,
    with_extraction: bool = True,
    retrieval_only: bool = False,
    llm: LLMClient | None = None,
    embeddings: Embeddings | None = None,
    rerankers: dict[str, Reranker | None] | None = None,
    progress: Callable[[str], None] = print,
) -> tuple[list[ConfigResult], dict[str, Any]]:
    """Ingest the corpus once into an isolated temp store, then evaluate each retrieval configuration."""
    with tempfile.TemporaryDirectory(prefix="rag-eval-") as tmp:
        settings = base_settings.model_copy(
            update={"data_dir": Path(tmp), "vector_store": "chroma", "models_dir": base_settings.models_path}
        )
        embeddings = CachedQueryEmbeddings(embeddings or get_embeddings(settings))
        services = build_services(settings, llm=llm, embeddings=embeddings, reranker=None)
        progress(f"Ingesting corpus from {corpus_dir} ...")
        ids = ingest_corpus(services, corpus_dir)
        progress(f"Ingested {len(ids)} documents")
        judge = Judge(services.llm) if use_judge and not retrieval_only else None

        results = []
        for name in config_names:
            cfg_settings = settings.model_copy(update=CONFIGS[name])
            if rerankers is not None and name in rerankers:
                reranker = rerankers[name]
            else:
                reranker = build_reranker(cfg_settings)
            if reranker is not None and hasattr(reranker, "warm_up"):
                reranker.warm_up()  # load the model before timing queries
            progress(f"\n=== Config '{name}': {CONFIGS[name]}")
            retriever = Retriever(services.retriever.store, cfg_settings, reranker)
            qa = QAService(retriever, services.llm, cfg_settings)
            item_results: list[ItemResult] = []
            aborted = None
            try:
                for n, item in enumerate(items, start=1):
                    if retrieval_only:
                        r = evaluate_retrieval(item, retriever, cfg_settings.retrieval_top_k)
                        ok = r.hit if item.answerable else True
                    else:
                        r = evaluate_item(item, qa, judge, cfg_settings.retrieval_top_k)
                        ok = r.must_contain_ok or r.refusal_correct
                    flag = "ERR " if r.error else ("ok  " if ok else "MISS")
                    progress(f"  [{n:>2}/{len(items)}] {flag} {item.id} {item.question[:70]}")
                    item_results.append(r)
            except QuotaExhausted as e:
                aborted = f"aborted after {len(item_results)}/{len(items)} questions: {e}"
                progress(f"  !! {aborted}")
            results.append(
                ConfigResult(
                    name=name,
                    settings={**CONFIGS[name], "top_k": cfg_settings.retrieval_top_k, "llm": services.llm.label},
                    summary=summarize(item_results),
                    items=item_results,
                    aborted=aborted,
                )
            )
            if aborted:
                return results, {}
        extraction = evaluate_extraction(services, ids) if with_extraction and not retrieval_only else {}
    return results, extraction
