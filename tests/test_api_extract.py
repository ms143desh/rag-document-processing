from pydantic import BaseModel, ValidationError

from app.schemas.extraction import Invoice


def test_invoice_extraction_with_post_validation(client, uploaded, fake_llm):
    fake_llm.handler = lambda m, s: Invoice(
        invoice_number="INV-2026-0042",
        invoice_date="December 16, 2025",
        due_date="2026-01-15",
        subtotal=1250.0,
        tax=100.0,
        total=1400.0,
    )
    resp = client.post("/extract", json={"document_id": uploaded["document_id"], "schema_name": "invoice"})
    body = resp.json()
    assert resp.status_code == 200
    assert body["data"]["invoice_number"] == "INV-2026-0042"
    assert body["data"]["invoice_date"] is None
    assert body["data"]["due_date"] == "2026-01-15"
    assert body["data"]["line_items"] == []
    assert any("invoice_date" in w for w in body["warnings"])
    assert any("does not match total" in w for w in body["warnings"])
    messages, schema = fake_llm.calls[-1]
    assert schema is Invoice
    assert "Invoice Number: INV-2026-0042" in messages[-1].content


def test_generic_extraction_default(client, uploaded):
    body = client.post("/extract", json={"document_id": uploaded["document_id"]}).json()
    assert body["schema_name"] == "generic"
    assert set(body["data"]) >= {"title", "parties", "key_points"}


def test_custom_schema(client, uploaded, fake_llm):
    def handler(messages, schema: type[BaseModel]):
        assert set(schema.model_fields) == {"invoice_id", "due", "items"}
        return schema(invoice_id="INV-2026-0042", due="2026-01-15")

    fake_llm.handler = handler
    resp = client.post(
        "/extract",
        json={
            "document_id": uploaded["document_id"],
            "schema_name": "custom",
            "custom_fields": [
                {"name": "invoice_id", "type": "string", "description": "Invoice number"},
                {"name": "due", "type": "date", "description": "Due date"},
                {"name": "items", "type": "list[string]", "description": "Line items", "required": True},
            ],
        },
    )
    body = resp.json()
    assert body["data"] == {"invoice_id": "INV-2026-0042", "due": "2026-01-15", "items": []}
    assert "Required field 'items' was not found in the document." in body["warnings"]


def test_custom_schema_requires_fields(client, uploaded):
    resp = client.post("/extract", json={"document_id": uploaded["document_id"], "schema_name": "custom"})
    assert resp.status_code == 400


def test_extraction_retries_once_on_validation_error(client, uploaded, fake_llm):
    attempts = []

    def handler(messages, schema):
        attempts.append(messages)
        if len(attempts) == 1:
            try:
                Invoice.model_validate({"total": "not-a-number"})
            except ValidationError as e:
                raise e
        return Invoice(total=1350.0)

    fake_llm.handler = handler
    body = client.post("/extract", json={"document_id": uploaded["document_id"], "schema_name": "invoice"}).json()
    assert body["data"]["total"] == 1350.0
    assert len(attempts) == 2
    assert "failed validation" in attempts[1][-1].content


def test_extraction_unknown_document(client):
    assert client.post("/extract", json={"document_id": "doc_nope"}).status_code == 404


def test_summary(client, uploaded):
    body = client.post(f"/documents/{uploaded['document_id']}/summary").json()
    assert body["summary"] == "Summary: fake summary."
    assert body["filename"] == "invoice.pdf"
