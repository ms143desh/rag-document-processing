import logging
import re
import time
from typing import Any

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.errors import BadRequestError, LLMProviderError
from app.ingestion.service import DocumentService
from app.llm.factory import LLMClient
from app.llm.prompts import EXTRACTION_PROMPT, EXTRACTION_RETRY, SUMMARY_PROMPT
from app.rag.retriever import Retriever
from app.schemas.api import CustomField, ExtractionResponse, SummaryResponse
from app.schemas.extraction import SCHEMA_REGISTRY, build_custom_schema

logger = logging.getLogger(__name__)

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def resolve_schema(schema_name: str, custom_fields: list[CustomField] | None) -> type[BaseModel]:
    if schema_name == "custom":
        if not custom_fields:
            raise BadRequestError("custom_fields are required when schema_name is 'custom'")
        return build_custom_schema(custom_fields)
    return SCHEMA_REGISTRY[schema_name]


def _is_date_key(key: str, custom_dates: set[str]) -> bool:
    return key in custom_dates or key == "date" or key.endswith("_date")


def normalize_dates(data: Any, warnings: list[str], custom_dates: set[str], path: str = "") -> Any:
    """Null out date fields that are not ISO YYYY-MM-DD (never guess a conversion)."""
    if isinstance(data, list):
        return [normalize_dates(v, warnings, custom_dates, f"{path}[{i}]") for i, v in enumerate(data)]
    if not isinstance(data, dict):
        return data
    result = {}
    for key, value in data.items():
        field_path = f"{path}.{key}" if path else key
        if _is_date_key(key, custom_dates) and isinstance(value, str) and not ISO_DATE.match(value):
            warnings.append(f"'{field_path}' value '{value}' is not an ISO date (YYYY-MM-DD); set to null.")
            value = None
        result[key] = normalize_dates(value, warnings, custom_dates, field_path)
    return result


def check_invoice_totals(data: dict[str, Any], warnings: list[str]) -> None:
    subtotal, tax, total = data.get("subtotal"), data.get("tax"), data.get("total")
    if None in (subtotal, tax, total):
        return
    if abs((subtotal + tax) - total) > max(abs(total) * 0.01, 0.01):
        warnings.append(f"subtotal ({subtotal}) + tax ({tax}) does not match total ({total}); please verify.")


class ExtractionService:
    def __init__(self, documents: DocumentService, retriever: Retriever, llm: LLMClient, settings: Settings):
        self.documents = documents
        self.retriever = retriever
        self.llm = llm
        self.settings = settings

    def _document_text(self, document_id: str, schema: type[BaseModel], warnings: list[str]) -> tuple[str, str]:
        record, loaded = self.documents.load(document_id)
        text = loaded.full_text
        if not text.strip():
            raise BadRequestError(f"Document '{document_id}' has no extractable text")
        max_chars = self.settings.extraction_full_text_max_chars
        if len(text) <= max_chars:
            return record.filename, text

        warnings.append("Document is large; extraction used the most relevant passages instead of the full text.")
        hits = {}
        for name, field in schema.model_fields.items():
            query = f"{name.replace('_', ' ')}: {field.description or ''}"
            for hit in self.retriever.search(query, top_k=3, document_ids=[document_id], apply_threshold=False):
                hits.setdefault(hit.chunk_id, hit)

        def order(h):
            _, page, idx = h.chunk_id.rsplit(":", 2)
            return int(page), int(idx)

        parts, size = [], 0
        for hit in sorted(hits.values(), key=order):
            block = f"--- Page {hit.page} ---\n{hit.content}"
            if size + len(block) > max_chars:
                break
            parts.append(block)
            size += len(block)
        return record.filename, "\n\n".join(parts)

    def extract(
        self,
        document_id: str,
        schema_name: str,
        custom_fields: list[CustomField] | None = None,
        instructions: str | None = None,
    ) -> ExtractionResponse:
        started = time.perf_counter()
        schema = resolve_schema(schema_name, custom_fields)
        warnings: list[str] = []
        filename, text = self._document_text(document_id, schema, warnings)
        messages = EXTRACTION_PROMPT.format_messages(
            schema_name=schema_name,
            filename=filename,
            document_text=text,
            extra_instructions=f"\n\nADDITIONAL INSTRUCTIONS\n{instructions}" if instructions else "",
        )
        try:
            result = self.llm.structured(messages, schema)
        except (ValidationError, OutputParserException) as e:
            logger.info("Extraction output failed validation; retrying once")
            messages.append(HumanMessage(EXTRACTION_RETRY.format(validation_error=str(e)[:2000])))
            try:
                result = self.llm.structured(messages, schema)
            except (ValidationError, OutputParserException) as e2:
                raise LLMProviderError(f"Model output failed schema validation after retry: {e2}") from e2

        custom_dates = {f.name for f in custom_fields or [] if f.type == "date"}
        data = normalize_dates(result.model_dump(mode="json"), warnings, custom_dates)
        if schema_name == "invoice":
            check_invoice_totals(data, warnings)
        for f in custom_fields or []:
            if f.required and data.get(f.name) in (None, [], ""):
                warnings.append(f"Required field '{f.name}' was not found in the document.")

        return ExtractionResponse(
            document_id=document_id,
            schema_name=schema_name,
            data=data,
            warnings=warnings,
            model=self.llm.label,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    def summarize(self, document_id: str) -> SummaryResponse:
        started = time.perf_counter()
        record, loaded = self.documents.load(document_id)
        text = loaded.full_text
        if not text.strip():
            raise BadRequestError(f"Document '{document_id}' has no extractable text")
        text = text[: self.settings.extraction_full_text_max_chars]
        summary = self.llm.text(SUMMARY_PROMPT.format_messages(filename=record.filename, document_text=text))
        return SummaryResponse(
            document_id=document_id,
            filename=record.filename,
            summary=summary.strip(),
            model=self.llm.label,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
