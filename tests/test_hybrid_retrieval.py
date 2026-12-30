import pytest

from app.rag.keyword_index import tokenize
from app.services import build_services
from tests.conftest import HashEmbeddings


class OverlapReranker:
    """Deterministic stand-in for FlashRank: fraction of query terms present in the passage."""

    name = "fake"

    def __init__(self):
        self.calls = 0

    def score(self, query, passages):
        self.calls += 1
        terms = set(tokenize(query))
        return [len(terms & set(tokenize(p))) / max(len(terms), 1) for p in passages]


class BrokenReranker:
    name = "broken"

    def score(self, query, passages):
        raise RuntimeError("model unavailable")


DOCS = {
    "orders.md": "# Orders\n" + "\n\n".join(f"Order ORD-{1000 + i} shipped to client {i}." for i in range(30)),
    "travel.md": "# Travel Policy\n\n## Hotels\nHotel stays are capped at USD 250 per night.\n\n"
    "## Flights\nBusiness class requires VP approval for flights over 8 hours.",
}


def _services(settings, **overrides):
    reranker = overrides.pop("reranker_obj", None)
    for key, value in overrides.items():
        setattr(settings, key, value)
    services = build_services(settings, embeddings=HashEmbeddings(), reranker=reranker, llm=None)
    ids = {name: services.documents.ingest(name, text.encode()).document_id for name, text in DOCS.items()}
    return services, ids


def test_tokenize_keeps_identifiers_and_parts():
    assert tokenize("What is order ORD-1017's status?") == ["order", "ord-1017", "ord", "1017", "status"]
    assert "inv-2026-0042" in tokenize("Invoice INV-2026-0042")
    assert tokenize("Hotels and invoices") == ["hotel", "invoice"]


def test_bm25_finds_exact_identifier(settings):
    services, ids = _services(settings, retrieval_mode="hybrid")
    hits = services.retriever.search("ORD-1017", top_k=3)
    assert hits[0].keyword_score and "ORD-1017" in hits[0].content
    assert hits[0].document_id == ids["orders.md"]


def test_keyword_index_rebuilds_after_changes(settings):
    services, ids = _services(settings, retrieval_mode="hybrid")
    assert services.retriever.search("ORD-1017", top_k=1)
    services.documents.delete(ids["orders.md"])
    assert all(h.document_id != ids["orders.md"] for h in services.retriever.search("ORD-1017", top_k=5))


def test_hybrid_respects_document_filter(settings):
    services, ids = _services(settings, retrieval_mode="hybrid")
    hits = services.retriever.search("ORD-1017 hotel", top_k=5, document_ids=[ids["travel.md"]])
    assert hits and {h.document_id for h in hits} == {ids["travel.md"]}


def test_reranker_orders_results_and_filters_low_scores(settings):
    reranker = OverlapReranker()
    services, _ = _services(settings, retrieval_mode="hybrid", rerank_min_score=0.5, reranker_obj=reranker)
    hits = services.retriever.search("business class flights approval", top_k=3)
    assert reranker.calls == 1
    assert hits[0].section == "Travel Policy > Flights"
    assert hits[0].rerank_score == 1.0 and hits[0].score >= 0.5
    assert all(h.score >= 0.5 and h.rerank_score is not None for h in hits)
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)
    assert services.retriever.search("zebra giraffe", top_k=3) == []


def test_reranker_failure_falls_back_to_fused_ranking(settings):
    services, _ = _services(settings, retrieval_mode="hybrid", reranker_obj=BrokenReranker())
    hits = services.retriever.search("ORD-1017", top_k=3)
    assert hits and "ORD-1017" in hits[0].content and hits[0].rerank_score is None


@pytest.mark.parametrize("mode", ["dense", "hybrid"])
def test_modes_return_scored_hits(settings, mode):
    services, _ = _services(settings, retrieval_mode=mode)
    hits = services.retriever.search("hotel stays per night", top_k=2)
    assert hits and hits[0].section == "Travel Policy > Hotels"
    assert (hits[0].keyword_score is not None) == (mode == "hybrid")
