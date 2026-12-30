import math
import re
import statistics
from collections.abc import Iterable

from evals.dataset import Evidence


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def evidence_matches(filename: str, page: int, content: str, evidence: Evidence) -> bool:
    text = normalize(content)
    return filename == evidence.file and page == evidence.page and all(normalize(t) in text for t in evidence.terms)


def matched_evidence(contexts: list[tuple[str, int, str]], evidence: list[Evidence]) -> list[bool]:
    """For each evidence item, whether any (filename, page, content) context contains it."""
    return [any(evidence_matches(f, p, c, ev) for f, p, c in contexts) for ev in evidence]


def first_relevant_rank(contexts: list[tuple[str, int, str]], evidence: list[Evidence]) -> int | None:
    for rank, (f, p, c) in enumerate(contexts, start=1):
        if any(evidence_matches(f, p, c, ev) for ev in evidence):
            return rank
    return None


def contains_all(answer: str, must_contain: list[str]) -> bool:
    text = normalize(answer)
    return all(any(normalize(alt) in text for alt in item.split("|")) for item in must_contain)


def mean(values: Iterable[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return round(statistics.fmean(vals), 4) if vals else None


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(pct / 100 * len(ordered)) - 1)
    return round(ordered[index], 1)
