import json
from typing import Literal

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.schemas.api import CustomField

MAX_TOOL_OUTPUT_CHARS = 4000


class SearchArgs(BaseModel):
    query: str = Field(description="Semantic search query")
    document_ids: list[str] | None = Field(None, description="Optional document ids to restrict the search")
    top_k: int = Field(5, ge=1, le=10, description="Number of passages to return")


class QuestionArgs(BaseModel):
    question: str = Field(description="The factual question to answer from the documents")
    document_ids: list[str] | None = Field(None, description="Optional document ids to restrict the answer")


class ExtractArgs(BaseModel):
    document_id: str = Field(description="Id of the document to extract from")
    schema_name: Literal["generic", "invoice", "contract", "custom"] = Field(
        "generic", description="Extraction schema to use"
    )
    custom_fields: list[CustomField] | None = Field(None, description="Field definitions when schema_name='custom'")


class DocumentArgs(BaseModel):
    document_id: str = Field(description="Id of the document")


def truncate(text: str, limit: int = MAX_TOOL_OUTPUT_CHARS) -> str:
    return text if len(text) <= limit else text[:limit] + "... [truncated]"


def build_tools(services, allowed_ids: list[str] | None = None) -> list[BaseTool]:
    """Read-only tools wrapping the application services, optionally scoped to `allowed_ids`."""

    def scope(ids: list[str] | None) -> list[str] | None:
        if not allowed_ids:
            return ids
        return ([i for i in ids if i in allowed_ids] or allowed_ids) if ids else allowed_ids

    def check(document_id: str) -> None:
        if allowed_ids and document_id not in allowed_ids:
            raise ValueError(f"Document '{document_id}' is outside the allowed scope {allowed_ids}")

    def list_documents() -> str:
        docs = [
            {"document_id": d.document_id, "filename": d.filename, "pages": d.pages}
            for d in services.documents.list_all()
            if not allowed_ids or d.document_id in allowed_ids
        ]
        return json.dumps(docs)

    def search_documents(query: str, document_ids: list[str] | None = None, top_k: int = 5) -> str:
        hits = services.retriever.search(query, top_k=top_k, document_ids=scope(document_ids))
        return json.dumps([h.model_dump() for h in hits])

    def answer_question(question: str, document_ids: list[str] | None = None) -> str:
        return services.qa.answer(question, document_ids=scope(document_ids)).model_dump_json()

    def extract_structured_data(
        document_id: str, schema_name: str = "generic", custom_fields: list[CustomField] | None = None
    ) -> str:
        check(document_id)
        fields = [CustomField.model_validate(f) for f in custom_fields] if custom_fields else None
        return services.extraction.extract(document_id, schema_name, fields).model_dump_json()

    def summarize_document(document_id: str) -> str:
        check(document_id)
        return services.extraction.summarize(document_id).summary

    return [
        StructuredTool.from_function(
            list_documents, name="list_documents", description="List available documents (ids, filenames, pages)."
        ),
        StructuredTool.from_function(
            search_documents,
            name="search_documents",
            description="Semantic search over document passages.",
            args_schema=SearchArgs,
        ),
        StructuredTool.from_function(
            answer_question,
            name="answer_question",
            description="Grounded Q&A with citations over the documents.",
            args_schema=QuestionArgs,
        ),
        StructuredTool.from_function(
            extract_structured_data,
            name="extract_structured_data",
            description="Extract structured JSON from one document (generic, invoice, contract or custom fields).",
            args_schema=ExtractArgs,
        ),
        StructuredTool.from_function(
            summarize_document,
            name="summarize_document",
            description="Summarise one document.",
            args_schema=DocumentArgs,
        ),
    ]
