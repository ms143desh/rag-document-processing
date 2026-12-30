from dataclasses import dataclass

from langchain_core.embeddings import Embeddings

from app.agent.agent import DocumentAgent
from app.config import Settings
from app.extraction.extractor import ExtractionService
from app.history import HistoryStore, data_store_id
from app.ingestion.registry import DocumentRegistry
from app.ingestion.service import DocumentService
from app.llm.factory import LLMClient, get_embeddings, get_llm_client
from app.rag.qa import QAService
from app.rag.reranker import FlashRankReranker, Reranker
from app.rag.retriever import Retriever
from app.rag.vector_store import create_vector_store


@dataclass
class Services:
    settings: Settings
    llm: LLMClient
    documents: DocumentService
    retriever: Retriever
    qa: QAService
    extraction: ExtractionService
    agent: DocumentAgent
    history: HistoryStore
    data_id: str


_UNSET = object()


def build_reranker(settings: Settings) -> Reranker | None:
    if settings.reranker == "flashrank":
        return FlashRankReranker(settings.reranker_model, settings.models_path)
    return None


def build_services(
    settings: Settings,
    llm: LLMClient | None = None,
    embeddings: Embeddings | None = None,
    reranker: Reranker | None | object = _UNSET,
) -> Services:
    llm = llm or get_llm_client(settings)
    store = create_vector_store(settings, embeddings or get_embeddings(settings))
    documents = DocumentService(settings, DocumentRegistry(settings.registry_path), store)
    retriever = Retriever(store, settings, build_reranker(settings) if reranker is _UNSET else reranker)
    services = Services(
        settings=settings,
        llm=llm,
        documents=documents,
        retriever=retriever,
        qa=QAService(retriever, llm, settings),
        extraction=ExtractionService(documents, retriever, llm, settings),
        agent=None,  # type: ignore[arg-type]
        history=HistoryStore(settings.data_dir / "history.json"),
        data_id=data_store_id(settings.data_dir),
    )
    services.agent = DocumentAgent(services, settings.agent_max_iterations)
    return services
