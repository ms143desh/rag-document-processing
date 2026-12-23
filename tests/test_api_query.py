from app.llm.prompts import NOT_FOUND_ANSWER
from app.rag.qa import QAResult


def test_search_returns_relevant_chunk_with_metadata(client, uploaded):
    resp = client.post("/search", json={"query": "late payments fee per month", "top_k": 3})
    results = resp.json()["results"]
    assert results
    top = results[0]
    assert top["document_id"] == uploaded["document_id"]
    assert top["page"] == 2
    assert "Late payments" in top["content"]
    assert not top["content"].startswith("[invoice.pdf")


def test_query_maps_citations_and_drops_unknown_ids(client, uploaded, fake_llm):
    resp = client.post("/query", json={"question": "What is the total amount due on the invoice?"})
    body = resp.json()
    assert resp.status_code == 200
    assert body["answer_found"] is True
    assert [c["source_id"] for c in body["citations"]] == ["S1"]
    assert body["citations"][0]["document_id"] == uploaded["document_id"]
    assert body["citations"][0]["page"] in (1, 2)
    assert "Discarded citations referring to unknown sources." in body["warnings"]
    assert body["model"] == "fake:model"
    human = fake_llm.calls[-1][0][-1].content
    assert "<context>" in human and "[S1] (file: invoice.pdf" in human


def test_query_without_relevant_context_skips_llm(client, uploaded, fake_llm):
    body = client.post("/query", json={"question": "zebra"}).json()
    assert body["answer_found"] is False
    assert body["answer"] == NOT_FOUND_ANSWER
    assert fake_llm.calls == []


def test_answer_without_valid_citations_is_low_confidence(client, uploaded, fake_llm):
    fake_llm.handler = lambda m, s: QAResult(answer="USD 1,350", answer_found=True, confidence="high", citations=[])
    body = client.post("/query", json={"question": "total amount due invoice"}).json()
    assert body["confidence"] == "low"


def test_mmr_search_and_document_filter(client, services):
    services.settings.retrieval_use_mmr = True
    services.settings.retrieval_fetch_k = 10
    services.settings.chunk_size, services.settings.chunk_overlap = 100, 0
    a = client.post("/documents", files={"files": ("a.md", b"contract termination notice\n\n" * 40)}).json()[0]
    b = client.post("/documents", files={"files": ("b.md", b"termination notice period is 90 days. " * 2)}).json()[0]
    assert a["chunks"] > 2

    results = client.post("/search", json={"query": "termination notice", "top_k": 2}).json()["results"]
    assert len(results) == 2
    assert results[0]["score"] >= results[1]["score"]

    scoped = {"query": "termination notice", "top_k": 5, "document_ids": [b["document_id"]]}
    only_b = client.post("/search", json=scoped).json()["results"]
    assert only_b and {r["document_id"] for r in only_b} == {b["document_id"]}
