import json

from langchain_core.messages import AIMessage, ToolMessage


def test_agent_runs_tools_and_returns_steps(client, uploaded, fake_llm):
    doc_id = uploaded["document_id"]
    fake_llm.chat_model.script = [
        AIMessage(content="", tool_calls=[{"name": "list_documents", "args": {}, "id": "c1"}]),
        AIMessage(
            content="",
            tool_calls=[{"name": "extract_structured_data", "args": {"document_id": doc_id}, "id": "c2"}],
        ),
        AIMessage(content="The invoice total is 1350."),
    ]
    body = client.post("/agent", json={"instruction": "What is the total of the ACME invoice?"}).json()
    assert body["output"] == "The invoice total is 1350."
    assert [s["tool"] for s in body["steps"]] == ["list_documents", "extract_structured_data"]
    listed = json.loads(body["steps"][0]["output_preview"])
    assert listed[0]["document_id"] == doc_id
    tool_messages = [m for m in fake_llm.chat_model.received[-1] if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 2


def test_agent_scope_and_tool_errors(client, uploaded, fake_llm):
    fake_llm.chat_model.script = [
        AIMessage(content="", tool_calls=[{"name": "summarize_document", "args": {"document_id": "x"}, "id": "c1"}]),
        AIMessage(content="", tool_calls=[{"name": "nope", "args": {}, "id": "c2"}]),
        AIMessage(content=[{"type": "text", "text": "Could not find it."}]),
    ]
    body = client.post("/agent", json={"instruction": "Summarise x", "document_ids": [uploaded["document_id"]]}).json()
    assert body["output"] == "Could not find it."
    assert "outside the allowed scope" in body["steps"][0]["output_preview"]
    assert "Unknown tool" in body["steps"][1]["output_preview"]


def test_agent_stops_at_max_iterations(client, uploaded, fake_llm, services):
    call = {"name": "list_documents", "args": {}, "id": "c"}
    fake_llm.chat_model.script = [AIMessage(content="", tool_calls=[call]) for _ in range(10)]
    body = client.post("/agent", json={"instruction": "loop"}).json()
    assert len(body["steps"]) == services.settings.agent_max_iterations
    assert "maximum" in body["output"]
