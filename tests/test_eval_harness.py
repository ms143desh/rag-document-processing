import json

from evals.dataset import DEFAULT_DATASET, Evidence, GoldenItem, load_dataset
from evals.judge import Claim, JudgeVerdict
from evals.metrics import contains_all, evidence_matches, first_relevant_rank, matched_evidence, percentile
from evals.report import check_thresholds, render_markdown
from evals.runner import DEFAULT_CORPUS, run_evaluation
from tests.conftest import HashEmbeddings


def test_golden_dataset_is_valid():
    items = load_dataset(DEFAULT_DATASET)
    assert len(items) >= 50
    assert all(i.evidence and i.must_contain for i in items if i.answerable)
    assert sum(not i.answerable for i in items) >= 5
    corpus = {p.name for p in DEFAULT_CORPUS.iterdir()}
    assert {e.file for i in items for e in i.evidence} <= corpus


def test_metric_functions():
    ev = Evidence(file="a.pdf", page=2, terms=["Cloud Platform", "31%"])
    assert evidence_matches("a.pdf", 2, "Revenue for cloud   platform grew 31%.", ev)
    assert not evidence_matches("a.pdf", 1, "Revenue for cloud platform grew 31%.", ev)
    contexts = [("a.pdf", 1, "intro"), ("a.pdf", 2, "Cloud Platform up 31%")]
    assert first_relevant_rank(contexts, [ev]) == 2
    assert matched_evidence(contexts, [ev, Evidence(file="b.pdf", page=1, terms=["x"])]) == [True, False]
    assert contains_all("Revenue was USD 1,004.9 million", ["1,004.9|1004.9", "million"])
    assert not contains_all("Revenue was high", ["1,004.9|1004.9"])
    assert percentile([100, 200, 300, 400], 50) == 200 and percentile([100, 200, 300, 400], 95) == 400
    assert check_thresholds({"hit_rate": 0.8, "latency_p95_ms": 50}, {"hit_rate": {"min": 0.9}}) == [
        "hit_rate=0.8 < min 0.9"
    ]


def test_judge_verdict_scores():
    claims = [Claim(claim="a", supported=True), Claim(claim="b", supported=False)]
    v = JudgeVerdict(claims=claims, correctness="partially_correct", reason="r")
    assert v.faithfulness == 0.5 and v.correctness_score == 0.5
    assert JudgeVerdict(correctness="correct", reason="r").faithfulness == 1.0


def test_run_evaluation_end_to_end_offline(settings, fake_llm, tmp_path):
    from app.rag.qa import QAResult

    def handler(messages, schema):
        if schema is JudgeVerdict:
            return JudgeVerdict(claims=[Claim(claim="x", supported=True)], correctness="correct", reason="ok")
        if schema is QAResult:
            return QAResult(
                answer="USD 1,004.9 million [S1]",
                answer_found=True,
                confidence="high",
                citations=[{"source_id": "S1", "quote": "q"}],
            )
        return schema()

    fake_llm.handler = handler
    items = [
        GoldenItem(
            id="t1",
            question="Metric FY2024 FY2025 revenue gross margin operating income net income free cash flow",
            category="table",
            reference_answer="USD 1,004.9 million",
            must_contain=["1,004.9"],
            evidence=[Evidence(file="annual_report_2025.pdf", page=1, terms=["Revenue", "1,004.9"])],
        ),
        GoldenItem(
            id="t2", question="zebra giraffe", category="unanswerable", answerable=False, reference_answer="n/a"
        ),
    ]
    results, extraction = run_evaluation(
        settings,
        items,
        ["dense", "hybrid-norerank"],
        use_judge=True,
        with_extraction=False,
        llm=fake_llm,
        embeddings=HashEmbeddings(),
        rerankers={"dense": None, "hybrid-norerank": None},
        progress=lambda _: None,
    )
    assert [r.name for r in results] == ["dense", "hybrid-norerank"]
    hybrid = results[1]
    t1 = hybrid.items[0]
    assert t1.error is None and t1.hit and t1.must_contain_ok and t1.correctness == "correct"
    assert hybrid.items[1].refusal_correct is True
    assert hybrid.summary["hit_rate"] == 1.0 and hybrid.summary["latency_p95_ms"] is not None
    thresholds = json.loads((DEFAULT_CORPUS.parent / "evals" / "thresholds.json").read_text())
    md = render_markdown(results, extraction, thresholds)
    assert "| Retrieval hit rate @k |" in md and "## hybrid-norerank" in md


def test_retrieval_only_mode_and_quota_abort(settings, fake_llm):
    from app.errors import LLMProviderError

    items = load_dataset(DEFAULT_DATASET)[:3]
    results, extraction = run_evaluation(
        settings,
        items,
        ["hybrid-norerank"],
        retrieval_only=True,
        llm=fake_llm,
        embeddings=HashEmbeddings(),
        rerankers={"hybrid-norerank": None},
        progress=lambda _: None,
    )
    assert fake_llm.calls == [] and extraction == {}
    assert results[0].summary["hit_rate"] is not None and results[0].items[0].answer == ""

    def exhausted(messages, schema):
        raise LLMProviderError("Language model provider daily quota exhausted (X); retry tomorrow or upgrade")

    fake_llm.handler = exhausted
    results, _ = run_evaluation(
        settings,
        items,
        ["hybrid-norerank", "dense"],
        llm=fake_llm,
        embeddings=HashEmbeddings(),
        rerankers={"hybrid-norerank": None},
        progress=lambda _: None,
        with_extraction=False,
    )
    assert len(results) == 1 and results[0].aborted.startswith("aborted after")
