import json
from datetime import datetime
from pathlib import Path
from typing import Any

from evals.runner import ConfigResult

METRICS = [
    ("hit_rate", "Retrieval hit rate @k", "pct"),
    ("mrr", "MRR", "num"),
    ("context_recall", "Context recall", "pct"),
    ("citation_accuracy", "Citation accuracy", "pct"),
    ("citation_precision", "Citation precision", "pct"),
    ("answer_accuracy", "Answer accuracy (must-contain)", "pct"),
    ("correctness", "Answer correctness (judge)", "pct"),
    ("faithfulness", "Faithfulness (judge)", "pct"),
    ("refusal_accuracy", "Refusal accuracy (unanswerable)", "pct"),
    ("false_refusal_rate", "False refusal rate", "pct"),
    ("latency_p50_ms", "Latency p50 (ms)", "ms"),
    ("latency_p95_ms", "Latency p95 (ms)", "ms"),
    ("retrieval_p95_ms", "Retrieval p95 (ms)", "ms"),
]


def fmt(value: Any, kind: str) -> str:
    if value is None:
        return "-"
    if kind == "pct":
        return f"{value * 100:.1f}%"
    if kind == "ms":
        return f"{value:.0f}"
    return f"{value:.3f}"


def check_thresholds(summary: dict[str, Any], thresholds: dict[str, dict[str, float]]) -> list[str]:
    failures = []
    for metric, rule in thresholds.items():
        value = summary.get(metric)
        if value is None:
            continue
        if "min" in rule and value < rule["min"]:
            failures.append(f"{metric}={value} < min {rule['min']}")
        if "max" in rule and value > rule["max"]:
            failures.append(f"{metric}={value} > max {rule['max']}")
    return failures


def render_markdown(
    results: list[ConfigResult], extraction: dict[str, Any], thresholds: dict[str, dict[str, float]]
) -> str:
    lines = [f"# RAG evaluation report ({datetime.now():%Y-%m-%d %H:%M})", ""]
    lines.append("| Metric | " + " | ".join(r.name for r in results) + " | Threshold |")
    lines.append("|---|" + "---|" * len(results) + "---|")
    for key, label, kind in METRICS:
        rule = thresholds.get(key, {})
        limit = ""
        if "min" in rule:
            limit = f">= {fmt(rule['min'], kind)}"
        elif "max" in rule:
            limit = f"<= {fmt(rule['max'], kind)}"
        lines.append(f"| {label} | " + " | ".join(fmt(r.summary.get(key), kind) for r in results) + f" | {limit} |")
    if extraction.get("field_accuracy") is not None:
        acc = fmt(extraction["field_accuracy"], "pct")
        lines += ["", f"Extraction field accuracy: {acc} ({extraction['fields']} fields)"]
    for r in results:
        if r.aborted:
            lines += ["", f"> **{r.name}: {r.aborted}**"]
        lines += ["", f"## {r.name}", "", "| Category | n | Hit rate | Answer acc. | Correctness | Refusal acc. |"]
        lines.append("|---|---|---|---|---|---|")
        for cat, m in r.summary["by_category"].items():
            cells = [fmt(m[k], "pct") for k in ("hit_rate", "answer_accuracy", "correctness", "refusal_accuracy")]
            lines.append(f"| {cat} | {m['n']} | " + " | ".join(cells) + " |")
        failures = [i for i in r.items if i.error or i.must_contain_ok is False or i.refusal_correct is False]
        if failures:
            lines += ["", "Failures:", ""]
            for i in failures:
                detail = i.error or i.judge_reason or ""
                lines.append(f"- `{i.id}` {i.question} -> {i.answer[:160]!r} {detail}")
        failed = check_thresholds(r.summary, thresholds)
        lines += ["", f"Thresholds: {'PASS' if not failed else 'FAIL - ' + '; '.join(failed)}"]
    return "\n".join(lines) + "\n"


def write_reports(
    results: list[ConfigResult], extraction: dict[str, Any], thresholds: dict[str, dict[str, float]], out_dir: Path
) -> Path:
    run_dir = out_dir / datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    payload = {"configs": [r.model_dump() for r in results], "extraction": extraction, "thresholds": thresholds}
    (run_dir / "report.json").write_text(json.dumps(payload, indent=2, default=str))
    (run_dir / "report.md").write_text(render_markdown(results, extraction, thresholds))
    return run_dir
