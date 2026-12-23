from app.ingestion.service import DUPLICATE_WARNING


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_upload_list_get_delete(client, uploaded, settings):
    assert uploaded["filename"] == "invoice.pdf"
    assert uploaded["pages"] == 2
    assert uploaded["chunks"] >= 2
    assert uploaded["document_id"].startswith("doc_")

    assert [d["document_id"] for d in client.get("/documents").json()] == [uploaded["document_id"]]
    assert client.get(f"/documents/{uploaded['document_id']}").json()["sha256"] == uploaded["sha256"]
    assert (settings.uploads_dir / f"{uploaded['document_id']}.pdf").exists()

    assert client.delete(f"/documents/{uploaded['document_id']}").json()["deleted"] is True
    assert client.get("/documents").json() == []
    assert not (settings.uploads_dir / f"{uploaded['document_id']}.pdf").exists()
    assert client.post("/search", json={"query": "invoice"}).json()["results"] == []


def test_duplicate_upload_returns_existing(client, uploaded, invoice_pdf):
    again = client.post("/documents", files={"files": ("copy.pdf", invoice_pdf)}).json()[0]
    assert again["document_id"] == uploaded["document_id"]
    assert DUPLICATE_WARNING in again["warnings"]
    forced = client.post("/documents?force=true", files={"files": ("copy.pdf", invoice_pdf)}).json()[0]
    assert forced["document_id"] != uploaded["document_id"]


def test_multiple_files_and_text(client):
    resp = client.post(
        "/documents",
        files=[("files", ("a.txt", b"alpha " * 30)), ("files", ("b.md", b"# beta\n" + b"beta " * 30))],
    )
    assert resp.status_code == 200
    assert [d["content_type"] for d in resp.json()] == ["text/plain", "text/markdown"]


def test_upload_errors(client):
    bad_type = client.post("/documents", files={"files": ("a.exe", b"MZ...")})
    assert bad_type.status_code == 400 and bad_type.json()["error"] == "bad_request"
    assert client.post("/documents", files={"files": ("a.txt", b"")}).status_code == 400
    assert client.post("/documents", files={"files": ("fake.pdf", b"not a pdf")}).status_code == 400
    too_big = client.post("/documents", files={"files": ("big.txt", b"x" * (1024 * 1024 + 10))})
    assert too_big.status_code == 413


def test_unknown_document_404(client):
    resp = client.get("/documents/doc_missing")
    assert resp.status_code == 404
    assert resp.json()["request_id"]
    assert client.delete("/documents/doc_missing").status_code == 404
    assert client.post("/query", json={"question": "x", "document_ids": ["doc_missing"]}).status_code == 404


def test_api_key_required_when_configured(services):
    from fastapi.testclient import TestClient

    from app.main import create_app

    services.settings.api_key = "secret"
    with TestClient(create_app(services=services)) as c:
        assert c.get("/documents").status_code == 401
        assert c.get("/documents", headers={"X-API-Key": "wrong"}).status_code == 401
        assert c.get("/documents", headers={"X-API-Key": "secret"}).status_code == 200
        assert c.get("/health").status_code == 200


def test_embedding_provider_failure_returns_502(client, services):
    from app.llm.factory import ProviderSafeEmbeddings

    class AuthenticationError(Exception):
        pass

    class Broken:
        def embed_documents(self, texts):
            raise AuthenticationError("bad key sk-123")

        embed_query = embed_documents

    services.retriever.store.embeddings = ProviderSafeEmbeddings(Broken())
    services.retriever.store._store._embedding_function = services.retriever.store.embeddings
    resp = client.post("/documents", files={"files": ("a.txt", b"alpha " * 30)})
    assert resp.status_code == 502
    assert "sk-123" not in resp.text
    assert "check your API key" in resp.json()["detail"]
    assert client.get("/documents").json() == []


def test_duplicate_with_missing_vectors_is_reindexed(client, services, uploaded, invoice_pdf):
    store = services.retriever.store
    store.delete_document(uploaded["document_id"])
    again = client.post("/documents", files={"files": ("invoice.pdf", invoice_pdf)}).json()[0]
    assert again["document_id"] == uploaded["document_id"]
    assert "re-indexed into chroma" in again["warnings"][-1]
    assert store.count(uploaded["document_id"]) == uploaded["chunks"]


def test_reindex_rebuilds_chunks(client, services, uploaded):
    store = services.retriever.store
    store.delete_document(uploaded["document_id"])
    assert store.count(uploaded["document_id"]) == 0
    one = client.post(f"/documents/{uploaded['document_id']}/reindex").json()
    assert one["chunks"] == uploaded["chunks"] == store.count(uploaded["document_id"])
    assert [d["document_id"] for d in client.post("/documents/reindex").json()] == [uploaded["document_id"]]
    assert client.post("/documents/doc_missing/reindex").status_code == 404
    results = client.post("/search", json={"query": "late payments fee"}).json()["results"]
    assert results[0]["section"] in ("", "ACME Corp INVOICE", "Notes") and results[0]["chunk_type"] == "text"
