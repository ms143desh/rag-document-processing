import logging
import threading
from pathlib import Path
from typing import Protocol

logger = logging.getLogger(__name__)


class Reranker(Protocol):
    name: str

    def score(self, query: str, passages: list[str]) -> list[float]:
        """Relevance score in [0, 1] for each passage, in input order."""


class FlashRankReranker:
    """Local cross-encoder reranker (ONNX, CPU). The model is downloaded once into `cache_dir`."""

    name = "flashrank"

    def __init__(self, model_name: str, cache_dir: Path, max_length: int = 512):
        self.model_name = model_name
        self.cache_dir = cache_dir
        self.max_length = max_length
        self._ranker = None
        self._lock = threading.Lock()

    def _load(self):
        if self._ranker is None:
            with self._lock:
                if self._ranker is None:
                    from flashrank import Ranker

                    self.cache_dir.mkdir(parents=True, exist_ok=True)
                    logger.info("Loading FlashRank model %s", self.model_name)
                    self._ranker = Ranker(
                        model_name=self.model_name,
                        cache_dir=str(self.cache_dir),
                        max_length=self.max_length,
                        log_level="WARNING",
                    )
        return self._ranker

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        from flashrank import RerankRequest

        results = self._load().rerank(
            RerankRequest(query=query, passages=[{"id": i, "text": p} for i, p in enumerate(passages)])
        )
        by_id = {r["id"]: float(r["score"]) for r in results}
        return [by_id.get(i, 0.0) for i in range(len(passages))]

    def warm_up(self) -> None:
        self._load()
