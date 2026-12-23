import logging
from typing import Any, TypeVar

from langchain_core.embeddings import Embeddings
from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.errors import LLMProviderError, LLMTimeoutError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

TRUNCATED_REASONS = {"max_tokens", "length"}


def message_text(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)


def call_provider(fn: Any, arg: Any, kind: str = "Language model") -> Any:
    """Invoke a provider call, mapping SDK/network errors to API errors (502/504) without leaking details."""
    try:
        return fn(arg)
    except (ValidationError, OutputParserException):
        raise
    except Exception as e:
        name = type(e).__name__
        lowered = f"{name} {e}".lower()  # used for matching only; the message itself is never returned
        logger.warning("%s provider call failed: %s", kind, name)
        if isinstance(e, TimeoutError) or "timeout" in name.lower():
            raise LLMTimeoutError(f"{kind} provider did not respond in time") from e
        if any(m in lowered for m in ("authentication", "permission", "api key not valid", "api_key_invalid")):
            raise LLMProviderError(f"{kind} provider rejected the credentials ({name}); check your API key") from e
        if "per day" in lowered or "perday" in lowered:
            raise LLMProviderError(f"{kind} provider daily quota exhausted ({name}); retry tomorrow or upgrade") from e
        if any(m in lowered for m in ("ratelimit", "rate limit", "resource_exhausted", "resourceexhausted", "429")):
            raise LLMProviderError(f"{kind} provider rate limit / quota exceeded ({name}); retry later") from e
        if isinstance(e, ConnectionError) or any(
            m in name.lower() for m in ("connecterror", "connectionerror", "remoteprotocolerror", "readerror")
        ):
            raise LLMProviderError(f"{kind} provider is unreachable ({name}); check network and retry") from e
        if any(m in lowered for m in ("503", "unavailable", "overloaded", "high demand")):
            raise LLMProviderError(f"{kind} provider is temporarily overloaded ({name}); retry later") from e
        raise LLMProviderError(f"{kind} provider error ({name})") from e


class ProviderSafeEmbeddings(Embeddings):
    """Wraps an Embeddings implementation so provider failures surface as 502/504 API errors."""

    def __init__(self, inner: Embeddings):
        self.inner = inner

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return call_provider(self.inner.embed_documents, texts, "Embedding")

    def embed_query(self, text: str) -> list[float]:
        return call_provider(self.inner.embed_query, text, "Embedding")


class LLMClient:
    """Thin wrapper around a LangChain chat model that normalises structured output and provider errors."""

    def __init__(self, chat_model: BaseChatModel, label: str, structured_method: str | None = None):
        self.chat_model = chat_model
        self.label = label
        self.structured_method = structured_method

    def structured(self, messages: list[BaseMessage], schema: type[T]) -> T:
        kwargs = {"method": self.structured_method} if self.structured_method else {}
        runnable = self.chat_model.with_structured_output(schema, include_raw=True, **kwargs)
        output = self._call(runnable.invoke, messages)
        raw, result = output.get("raw"), output.get("parsed")
        meta = getattr(raw, "response_metadata", None) or {}
        if str(meta.get("finish_reason") or meta.get("stop_reason") or "").lower() in TRUNCATED_REASONS:
            raise LLMProviderError("Model output was truncated (token limit reached); increase LLM_MAX_TOKENS")
        if output.get("parsing_error") is not None:
            raise output["parsing_error"]
        if result is None:
            raise OutputParserException("Model returned no structured output")
        return result if isinstance(result, schema) else schema.model_validate(result)

    def text(self, messages: list[BaseMessage]) -> str:
        return message_text(self._call(self.chat_model.invoke, messages))

    def invoke(self, runnable: Any, messages: list[BaseMessage]) -> AIMessage:
        return self._call(runnable.invoke, messages)

    @staticmethod
    def _call(fn: Any, arg: Any) -> Any:
        return call_provider(fn, arg)


def get_chat_model(settings: Settings) -> BaseChatModel:
    if settings.llm_provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=settings.anthropic_chat_model,
            api_key=settings.anthropic_api_key,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            timeout=settings.llm_timeout_seconds,
            max_retries=2,
        )
    if settings.llm_provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        # Thinking tokens count against max_output_tokens, so reserve room for them on top of LLM_MAX_TOKENS.
        budget = settings.gemini_thinking_budget
        return ChatGoogleGenerativeAI(
            model=settings.gemini_chat_model,
            google_api_key=settings.google_api_key,
            temperature=settings.llm_temperature,
            max_output_tokens=settings.llm_max_tokens + (8192 if budget < 0 else budget),
            thinking_budget=budget,
            timeout=settings.llm_timeout_seconds,
            max_retries=2,
        )
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=settings.openai_chat_model,
        api_key=settings.openai_api_key,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
        timeout=settings.llm_timeout_seconds,
        max_retries=2,
    )


def get_llm_client(settings: Settings) -> LLMClient:
    method = "function_calling" if settings.llm_provider == "openai" else None
    return LLMClient(get_chat_model(settings), settings.model_label, structured_method=method)


def get_embeddings(settings: Settings) -> Embeddings:
    if settings.embedding_provider == "local":
        try:
            from langchain_huggingface import HuggingFaceEmbeddings
        except ImportError as e:
            raise RuntimeError(
                "EMBEDDING_PROVIDER=local requires: pip install -r requirements-local-embeddings.txt "
                "(Docker: set INSTALL_LOCAL_EMBEDDINGS=true and rebuild)"
            ) from e
        return HuggingFaceEmbeddings(model_name=settings.local_embedding_model)
    if settings.embedding_provider == "gemini":
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        return ProviderSafeEmbeddings(
            GoogleGenerativeAIEmbeddings(model=settings.gemini_embedding_model, google_api_key=settings.google_api_key)
        )
    from langchain_openai import OpenAIEmbeddings

    return ProviderSafeEmbeddings(
        OpenAIEmbeddings(model=settings.openai_embedding_model, api_key=settings.openai_api_key, max_retries=2)
    )
