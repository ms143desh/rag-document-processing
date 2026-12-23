"""Integration tests for the MongoDB vector store backend.

Requires a MongoDB with Atlas Vector Search, e.g.:
    docker run -d --name mongo-test -p 27018:27017 mongodb/mongodb-atlas-local:8.0
    MONGODB_TEST_URI="mongodb://localhost:27018/?directConnection=true" pytest -m integration
"""

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services import build_services
from tests.conftest import HashEmbeddings

MONGODB_TEST_URI = os.getenv("MONGODB_TEST_URI")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not MONGODB_TEST_URI, reason="set MONGODB_TEST_URI to run MongoDB integration tests"),
]


@pytest.fixture
def mongo_services(tmp_path, fake_llm):
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        openai_api_key="test",
        vector_store="mongodb",
        mongodb_uri=MONGODB_TEST_URI,
        mongodb_database="rag_test",
        mongodb_collection=f"chunks_{uuid.uuid4().hex[:8]}",
        retrieval_use_mmr=True,
        retrieval_fetch_k=10,
    )
    services = build_services(settings, llm=fake_llm, embeddings=HashEmbeddings())
    yield services
    services.retriever.store.collection.drop()


@pytest.fixture
def mongo_client(mongo_services):
    with TestClient(create_app(services=mongo_services)) as c:
        yield c


def test_mongodb_upload_search_query_delete(mongo_client, mongo_services, invoice_pdf, fake_llm):
    assert mongo_client.get("/health").json()["vector_store"] == "mongodb"
    assert mongo_client.post("/search", json={"query": "anything"}).json()["results"] == []

    doc = mongo_client.post("/documents", files={"files": ("invoice.pdf", invoice_pdf)}).json()[0]
    other = mongo_client.post("/documents", files={"files": ("policy.md", b"remote work policy " * 20)}).json()[0]
    store = mongo_services.retriever.store
    assert store.count(doc["document_id"]) == doc["chunks"]

    results = mongo_client.post("/search", json={"query": "late payments fee per month", "top_k": 3}).json()["results"]
    assert results[0]["document_id"] == doc["document_id"]
    assert results[0]["page"] == 2
    assert 0 < results[0]["score"] <= 1
    assert not results[0]["content"].startswith("[invoice.pdf")

    scoped = {"query": "late payments", "top_k": 5, "document_ids": [other["document_id"]]}
    assert {r["document_id"] for r in mongo_client.post("/search", json=scoped).json()["results"]} <= {
        other["document_id"]
    }

    answer = mongo_client.post("/query", json={"question": "What is the total amount due on the invoice?"}).json()
    assert answer["citations"][0]["document_id"] == doc["document_id"]

    assert mongo_client.delete(f"/documents/{doc['document_id']}").status_code == 200
    assert store.count(doc["document_id"]) == 0


def test_missing_vector_index_is_recreated_on_startup(mongo_services, invoice_pdf):
    store = mongo_services.retriever.store
    doc = mongo_services.documents.ingest("invoice.pdf", invoice_pdf)
    store.collection.drop_search_index(store.index_name)
    store._wait(lambda: store._index() is None, "index drop")

    restarted = build_services(mongo_services.settings, llm=mongo_services.llm, embeddings=HashEmbeddings())
    hits = restarted.retriever.search("late payments fee", document_ids=[doc.document_id], apply_threshold=False)
    assert hits and hits[0].document_id == doc.document_id
