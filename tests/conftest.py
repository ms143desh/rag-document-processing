import hashlib
import math
import re
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage
from pydantic import BaseModel

from app.config import Settings
from app.llm.factory import LLMClient
from app.main import create_app
from app.rag.qa import QAResult
from app.services import Services, build_services
from scripts.simple_pdf import build_pdf

DIM = 256


class HashEmbeddings(Embeddings):
    """Deterministic bag-of-words embeddings so semantic search behaves sensibly without an API."""

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * DIM
        for token in re.findall(r"[a-z0-9]+", text.lower()):
            vec[int(hashlib.md5(token.encode()).hexdigest(), 16) % (DIM - 1)] += 1.0
        vec[-1] = 1.0
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class FakeToolChatModel:
    """Scripted chat model for the agent loop (supports bind_tools + invoke)."""

    def __init__(self):
        self.script: list[AIMessage] = []
        self.received: list[list] = []

    def bind_tools(self, tools):
        self.tools = tools
        return self

    def invoke(self, messages):
        self.received.append(list(messages))
        return self.script.pop(0) if self.script else AIMessage(content="done")


def default_handler(messages, schema: type[BaseModel]) -> BaseModel:
    if schema is QAResult:
        return QAResult(
            answer="The total is USD 1,350.00 [S1].",
            answer_found=True,
            confidence="high",
            citations=[
                {"source_id": "S1", "quote": "Total Amount Due: USD 1,350.00"},
                {"source_id": "S99", "quote": "x"},
            ],
        )
    return schema()


class FakeLLM(LLMClient):
    def __init__(self):
        super().__init__(FakeToolChatModel(), "fake:model")
        self.handler: Callable = default_handler
        self.calls: list[tuple[list, type]] = []
        self.text_response = "Summary: fake summary."

    def structured(self, messages, schema):
        self.calls.append((messages, schema))
        return self.handler(messages, schema)

    def text(self, messages):
        self.calls.append((messages, str))
        return self.text_response


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path / "data", openai_api_key="test", max_upload_mb=1, reranker="none")


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def services(settings: Settings, fake_llm: FakeLLM) -> Services:
    return build_services(settings, llm=fake_llm, embeddings=HashEmbeddings())


@pytest.fixture
def client(services: Services):
    with TestClient(create_app(services=services)) as c:
        yield c


INVOICE_LINES = [
    "ACME Corp INVOICE",
    "Invoice Number: INV-2026-0042",
    "Invoice Date: December 16, 2025",
    "Payment due: January 15, 2026",
    "Bill To: Contoso Ltd",
    "Subtotal: USD 1,250.00",
    "Sales Tax: USD 100.00",
    "Total Amount Due: USD 1,350.00",
]


@pytest.fixture
def invoice_pdf() -> bytes:
    return build_pdf([INVOICE_LINES, ["Notes", "Late payments incur a fee of 1.5% per month."]])


@pytest.fixture
def uploaded(client, invoice_pdf) -> dict:
    resp = client.post("/documents", files={"files": ("invoice.pdf", invoice_pdf, "application/pdf")})
    assert resp.status_code == 200, resp.text
    return resp.json()[0]
