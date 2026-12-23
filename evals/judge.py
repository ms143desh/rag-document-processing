"""LLM-as-judge for faithfulness (claims supported by retrieved context) and answer correctness."""

from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.llm.factory import LLMClient

JUDGE_SYSTEM = """You are a strict evaluator of a retrieval-augmented question answering system.

You receive a question, a reference answer, the system's answer and the context passages the system was given.

1. FAITHFULNESS: split the system answer into atomic factual claims (ignore citation markers like [S1] and
   statements that information is missing). For each claim decide if it is directly supported by the CONTEXT
   (not by the reference answer and not by world knowledge).
2. CORRECTNESS: compare the system answer with the REFERENCE ANSWER:
   - correct: contains the key facts of the reference and nothing contradicting it (extra correct detail is fine)
   - partially_correct: some key facts present, others missing or imprecise
   - incorrect: wrong, contradicting, or does not answer the question
Be precise about numbers, dates and names."""

JUDGE_HUMAN = """QUESTION: {question}

REFERENCE ANSWER: {reference}

SYSTEM ANSWER: {answer}

CONTEXT:
{context}"""

JUDGE_PROMPT = ChatPromptTemplate.from_messages([("system", JUDGE_SYSTEM), ("human", JUDGE_HUMAN)])


class Claim(BaseModel):
    claim: str
    supported: bool


class JudgeVerdict(BaseModel):
    """Evaluation of one answer."""

    claims: list[Claim] = Field(default_factory=list, description="Atomic factual claims in the system answer")
    correctness: Literal["correct", "partially_correct", "incorrect"]
    reason: str = Field(description="One sentence explaining the correctness verdict")

    @property
    def faithfulness(self) -> float:
        return sum(c.supported for c in self.claims) / len(self.claims) if self.claims else 1.0

    @property
    def correctness_score(self) -> float:
        return {"correct": 1.0, "partially_correct": 0.5, "incorrect": 0.0}[self.correctness]


class Judge:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    def evaluate(self, question: str, reference: str, answer: str, contexts: list[str]) -> JudgeVerdict:
        context = "\n\n".join(f"[{i}] {c}" for i, c in enumerate(contexts, start=1)) or "(no context)"
        messages = JUDGE_PROMPT.format_messages(question=question, reference=reference, answer=answer, context=context)
        return self.llm.structured(messages, JudgeVerdict)
