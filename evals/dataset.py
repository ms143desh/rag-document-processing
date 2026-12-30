import json
from pathlib import Path

from pydantic import BaseModel, Field

DEFAULT_DATASET = Path(__file__).resolve().parent.parent / "tests" / "eval" / "golden_dataset.jsonl"


class Evidence(BaseModel):
    file: str
    page: int
    terms: list[str] = Field(description="All terms must appear in a retrieved chunk for the evidence to count")


class GoldenItem(BaseModel):
    id: str
    question: str
    category: str
    answerable: bool = True
    reference_answer: str
    must_contain: list[str] = Field(default_factory=list, description="Each entry: alternatives separated by '|'")
    evidence: list[Evidence] = Field(default_factory=list)


def load_dataset(path: Path = DEFAULT_DATASET) -> list[GoldenItem]:
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    items = [GoldenItem.model_validate(json.loads(ln)) for ln in lines]
    if len({i.id for i in items}) != len(items):
        raise ValueError(f"Duplicate ids in {path}")
    return items
