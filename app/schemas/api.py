from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class DocumentInfo(BaseModel):
    document_id: str
    filename: str
    content_type: str
    pages: int
    chunks: int
    sha256: str
    created_at: datetime
    warnings: list[str] = Field(default_factory=list)


class DocumentRecord(DocumentInfo):
    stored_filename: str


class DeleteResponse(BaseModel):
    document_id: str
    deleted: bool


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    document_ids: list[str] | None = None


class SearchHit(BaseModel):
    content: str
    score: float = Field(description="Final relevance: rerank/fusion blend if reranking, else cosine (dense) or RRF")
    document_id: str
    filename: str
    page: int
    chunk_id: str
    section: str = ""
    chunk_type: str = "text"
    dense_score: float | None = None
    keyword_score: float | None = None
    rerank_score: float | None = None


class SearchResponse(BaseModel):
    query: str
    results: list[SearchHit]


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    document_ids: list[str] | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    save_history: bool = Field(default=True, description="Store the question and answer in the server-side history")


class Citation(BaseModel):
    source_id: str
    document_id: str
    filename: str
    page: int
    quote: str
    section: str = ""
    chunk_id: str = ""


class QueryResponse(BaseModel):
    question: str
    answer: str
    answer_found: bool
    confidence: Literal["high", "medium", "low"]
    citations: list[Citation]
    warnings: list[str] = Field(default_factory=list)
    model: str
    latency_ms: int
    retrieval_ms: int = 0


class CustomField(BaseModel):
    name: str = Field(pattern=r"^[a-zA-Z_][a-zA-Z0-9_]*$", max_length=64)
    type: Literal["string", "number", "integer", "boolean", "date", "list[string]"] = "string"
    description: str = Field(min_length=1, max_length=500)
    required: bool = False


class ExtractRequest(BaseModel):
    document_id: str
    schema_name: Literal["generic", "invoice", "contract", "custom"] = "generic"
    custom_fields: list[CustomField] | None = Field(default=None, max_length=50)
    instructions: str | None = Field(default=None, max_length=2000)


class ExtractionResponse(BaseModel):
    document_id: str
    schema_name: str
    data: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)
    model: str
    latency_ms: int


class SummaryResponse(BaseModel):
    document_id: str
    filename: str
    summary: str
    model: str
    latency_ms: int


class AgentRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=4000)
    document_ids: list[str] | None = None


class AgentStep(BaseModel):
    tool: str
    tool_input: dict[str, Any]
    output_preview: str


class AgentResponse(BaseModel):
    output: str
    steps: list[AgentStep]
    model: str
    latency_ms: int


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None
    request_id: str | None = None
