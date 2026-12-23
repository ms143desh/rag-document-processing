import pytest

from app.config import Settings
from app.errors import LLMProviderError, LLMTimeoutError
from app.llm.factory import ProviderSafeEmbeddings, call_provider, get_embeddings, get_llm_client


@pytest.mark.parametrize(
    ("llm", "embed", "keys", "chat_cls", "embed_cls"),
    [
        ("openai", "openai", {"openai_api_key": "k"}, "ChatOpenAI", "OpenAIEmbeddings"),
        ("anthropic", "openai", {"openai_api_key": "k", "anthropic_api_key": "k"}, "ChatAnthropic", "OpenAIEmbeddings"),
        ("gemini", "gemini", {"google_api_key": "k"}, "ChatGoogleGenerativeAI", "GoogleGenerativeAIEmbeddings"),
        (
            "anthropic",
            "gemini",
            {"anthropic_api_key": "k", "google_api_key": "k"},
            "ChatAnthropic",
            "GoogleGenerativeAIEmbeddings",
        ),
    ],
)
def test_provider_selection(llm, embed, keys, chat_cls, embed_cls):
    settings = Settings(_env_file=None, llm_provider=llm, embedding_provider=embed, **keys)
    settings.validate_keys()
    client = get_llm_client(settings)
    embeddings = get_embeddings(settings)
    assert type(client.chat_model).__name__ == chat_cls
    assert isinstance(embeddings, ProviderSafeEmbeddings)
    assert type(embeddings.inner).__name__ == embed_cls
    assert client.label == f"{llm}:{settings.chat_model_name}"


@pytest.mark.parametrize(
    ("llm", "embed", "keys", "missing"),
    [
        ("gemini", "gemini", {}, "GOOGLE_API_KEY"),
        ("openai", "gemini", {"google_api_key": "k"}, "OPENAI_API_KEY"),
        ("anthropic", "gemini", {"google_api_key": "k"}, "ANTHROPIC_API_KEY"),
        ("anthropic", "openai", {"anthropic_api_key": "k"}, "OPENAI_API_KEY"),
    ],
)
def test_missing_keys(llm, embed, keys, missing):
    with pytest.raises(RuntimeError, match=missing):
        Settings(_env_file=None, llm_provider=llm, embedding_provider=embed, **keys).validate_keys()


def _raise(exc):
    def fn(_):
        raise exc

    return fn


def test_call_provider_error_mapping():
    class ResourceExhausted(Exception):
        pass

    class APITimeoutError(Exception):
        pass

    with pytest.raises(LLMProviderError, match="rate limit"):
        call_provider(_raise(ResourceExhausted("quota")), None)
    long_daily = "429 RESOURCE_EXHAUSTED " + "x" * 500 + " Embed content requests per day limit exceeded"
    with pytest.raises(LLMProviderError, match="daily quota exhausted"):
        call_provider(_raise(ResourceExhausted(long_daily)), None)
    with pytest.raises(LLMProviderError, match="check your API key"):
        call_provider(_raise(ValueError("400 API key not valid. secret-abc")), None)
    with pytest.raises(LLMTimeoutError):
        call_provider(_raise(APITimeoutError()), None)

    class ConnectError(Exception):
        pass

    with pytest.raises(LLMProviderError, match="unreachable"):
        call_provider(_raise(ConnectError("dns")), None)
    with pytest.raises(LLMProviderError) as info:
        call_provider(_raise(RuntimeError("boom secret-abc")), None)
    assert "secret-abc" not in info.value.detail


class _StubStructured:
    def __init__(self, output):
        self.output = output

    def with_structured_output(self, schema, include_raw=False, **kwargs):
        assert include_raw
        return self

    def invoke(self, messages):
        return self.output


def test_structured_rejects_truncated_output():
    from langchain_core.messages import AIMessage

    from app.llm.factory import LLMClient
    from app.rag.qa import QAResult

    partial = QAResult(answer="x", answer_found=True, confidence="high")
    for meta in ({"finish_reason": "MAX_TOKENS"}, {"finish_reason": "length"}, {"stop_reason": "max_tokens"}):
        client = LLMClient(_StubStructured({"raw": AIMessage("", response_metadata=meta), "parsed": partial}), "stub")
        with pytest.raises(LLMProviderError, match="truncated"):
            client.structured([], QAResult)
    done = AIMessage("", response_metadata={"finish_reason": "STOP"})
    ok = LLMClient(_StubStructured({"raw": done, "parsed": partial}), "s")
    assert ok.structured([], QAResult) is partial


def test_relevance_threshold_defaults_per_embedding_provider():
    assert Settings(_env_file=None, embedding_provider="openai").effective_relevance_threshold == 0.25
    assert Settings(_env_file=None, embedding_provider="gemini").effective_relevance_threshold == 0.6
    explicit = Settings(_env_file=None, embedding_provider="gemini", relevance_score_threshold="0.4")
    assert explicit.effective_relevance_threshold == 0.4
    assert Settings(_env_file=None, relevance_score_threshold="").relevance_score_threshold is None


def test_gemini_reserves_tokens_for_thinking():
    s = Settings(_env_file=None, llm_provider="gemini", embedding_provider="gemini", google_api_key="k")
    model = get_llm_client(s).chat_model
    assert model.thinking_budget == s.gemini_thinking_budget
    assert model.max_output_tokens == s.llm_max_tokens + s.gemini_thinking_budget
