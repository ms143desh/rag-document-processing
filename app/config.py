from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Gemini embeddings score unrelated text around 0.5-0.6 cosine, so they need a higher cut-off than OpenAI.
DEFAULT_RELEVANCE_THRESHOLDS = {"openai": 0.25, "gemini": 0.6, "local": 0.25}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    llm_provider: Literal["openai", "anthropic", "gemini"] = "openai"
    embedding_provider: Literal["openai", "gemini", "local"] = "openai"
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    google_api_key: str | None = None
    openai_chat_model: str = "gpt-4o-mini"
    anthropic_chat_model: str = "claude-sonnet-4-5"
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_thinking_budget: int = 512
    openai_embedding_model: str = "text-embedding-3-small"
    gemini_embedding_model: str = "gemini-embedding-001"
    local_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    llm_temperature: float = 0.0
    llm_max_tokens: int = 1500
    llm_timeout_seconds: int = 60

    chunk_size: int = 1000
    chunk_overlap: int = 150
    retrieval_top_k: int = 5
    retrieval_fetch_k: int = 20
    retrieval_use_mmr: bool = True
    relevance_score_threshold: float | None = None
    retrieval_mode: Literal["hybrid", "dense"] = "hybrid"
    rrf_k: int = 60
    reranker: Literal["flashrank", "none"] = "flashrank"
    reranker_model: str = "ms-marco-MiniLM-L-12-v2"
    rerank_candidates: int = 20
    rerank_weight: float = 0.7
    rerank_min_score: float = 0.3
    models_dir: Path | None = None
    query_rewrite: bool = False
    extraction_full_text_max_chars: int = 60_000
    agent_max_iterations: int = 5

    vector_store: Literal["chroma", "mongodb"] = "chroma"
    data_dir: Path = Path("./data")
    chroma_collection: str = "documents"
    mongodb_uri: str = "mongodb://localhost:27017/?directConnection=true"
    mongodb_database: str = "rag_documents"
    mongodb_collection: str = "chunks"
    mongodb_vector_index: str = "vector_index"
    mongodb_index_timeout_seconds: int = 120

    ui_dist_dir: Path = Path(__file__).resolve().parent.parent / "ui" / "dist"

    max_upload_mb: int = 20
    api_key: str | None = None
    log_level: str = "INFO"

    @field_validator("openai_api_key", "anthropic_api_key", "google_api_key", "api_key", mode="before")
    @classmethod
    def _empty_to_none(cls, v: str | None) -> str | None:
        return v.strip() or None if isinstance(v, str) else v

    @field_validator("relevance_score_threshold", mode="before")
    @classmethod
    def _empty_threshold(cls, v: str | float | None) -> str | float | None:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("mongodb_uri", mode="before")
    @classmethod
    def _default_mongodb_uri(cls, v: str | None) -> str:
        return (v or "").strip() or "mongodb://localhost:27017/?directConnection=true"

    @property
    def effective_relevance_threshold(self) -> float:
        """Cosine-similarity cut-off; defaults depend on the embedding model's score distribution."""
        if self.relevance_score_threshold is not None:
            return self.relevance_score_threshold
        return DEFAULT_RELEVANCE_THRESHOLDS.get(self.embedding_provider, 0.25)

    @property
    def models_path(self) -> Path:
        return self.models_dir or self.data_dir / "models"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def registry_path(self) -> Path:
        return self.data_dir / "registry.json"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def chat_model_name(self) -> str:
        return {
            "anthropic": self.anthropic_chat_model,
            "gemini": self.gemini_chat_model,
        }.get(self.llm_provider, self.openai_chat_model)

    @property
    def model_label(self) -> str:
        return f"{self.llm_provider}:{self.chat_model_name}"

    def validate_keys(self) -> None:
        if (self.llm_provider == "openai" or self.embedding_provider == "openai") and not self.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required for the selected LLM_PROVIDER/EMBEDDING_PROVIDER")
        if self.llm_provider == "anthropic" and not self.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic")
        if (self.llm_provider == "gemini" or self.embedding_provider == "gemini") and not self.google_api_key:
            raise RuntimeError("GOOGLE_API_KEY is required for the selected LLM_PROVIDER/EMBEDDING_PROVIDER (gemini)")


@lru_cache
def get_settings() -> Settings:
    return Settings()
