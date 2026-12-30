from fastapi.testclient import TestClient

from app.main import create_app
from app.services import build_services
from tests.conftest import FakeLLM, HashEmbeddings


def test_query_is_saved_listed_deleted_and_cleared(client, uploaded):
    first = client.post("/query", json={"question": "What is the total amount due on the invoice?"}).json()
    client.post("/query", json={"question": "zebra"})
    client.post("/query", json={"question": "not saved", "save_history": False})

    history = client.get("/history").json()
    assert [h["question"] for h in history] == ["What is the total amount due on the invoice?", "zebra"]
    assert history[0]["response"]["answer"] == first["answer"]
    assert history[0]["response"]["citations"][0]["document_id"] == uploaded["document_id"]

    assert client.delete(f"/history/{history[1]['id']}").json() == {"deleted": 1}
    assert client.delete("/history/nope").status_code == 404
    assert client.delete("/history").json() == {"deleted": 1}
    assert client.get("/history").json() == []


def test_history_and_data_id_persist_with_data_dir_and_reset_with_it(settings, tmp_path):
    def make(data_dir):
        s = settings.model_copy(update={"data_dir": data_dir})
        return TestClient(create_app(services=build_services(s, llm=FakeLLM(), embeddings=HashEmbeddings())))

    with make(settings.data_dir) as c:
        data_id = c.get("/health").json()["data_id"]
        c.post("/documents", files={"files": ("a.txt", b"invoice total amount due " * 10)})
        c.post("/query", json={"question": "invoice total amount due?"})
    with make(settings.data_dir) as c:  # restart with the same data volume
        assert c.get("/health").json()["data_id"] == data_id
        assert len(c.get("/history").json()) == 1
    with make(tmp_path / "purged") as c:  # purged volume -> new id, no history
        assert c.get("/health").json()["data_id"] != data_id
        assert c.get("/history").json() == []
