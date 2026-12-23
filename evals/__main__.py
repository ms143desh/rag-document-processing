"""Run the RAG evaluation suite.

Usage:
    python -m evals                              # hybrid + dense baseline, with LLM judge
    python -m evals --configs hybrid --no-judge  # fast: retrieval/citation/answer metrics only
    python -m evals --limit 10                   # first 10 questions (smoke test)
    python -m evals --retrieval-only --configs hybrid,hybrid-norerank,dense   # no chat-model calls
Exit code 1 if the first config misses any threshold in evals/thresholds.json (use as a deploy gate).
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from app.config import get_settings
from evals.dataset import DEFAULT_DATASET, load_dataset
from evals.report import METRICS, check_thresholds, fmt, write_reports
from evals.runner import CONFIGS, DEFAULT_CORPUS, run_evaluation

RETRIEVAL_METRICS = {"hit_rate", "mrr", "context_recall"}

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--configs", default="hybrid,dense", help=f"comma-separated, from: {', '.join(CONFIGS)}")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--no-judge", action="store_true", help="skip LLM-judged faithfulness/correctness")
    parser.add_argument("--no-extraction", action="store_true")
    parser.add_argument(
        "--retrieval-only", action="store_true", help="retrieval metrics only: embeddings, no chat-model calls"
    )
    parser.add_argument("--thresholds", type=Path, default=Path(__file__).with_name("thresholds.json"))
    parser.add_argument("--out", type=Path, default=ROOT / "output" / "eval")
    args = parser.parse_args()

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    configs = [c.strip() for c in args.configs.split(",") if c.strip()]
    unknown = [c for c in configs if c not in CONFIGS]
    if unknown:
        parser.error(f"unknown config(s): {unknown}")

    settings = get_settings()
    settings.validate_keys()
    items = load_dataset(args.dataset)[: args.limit]
    thresholds = json.loads(args.thresholds.read_text())
    print(f"Evaluating {len(items)} questions | LLM {settings.model_label} | embeddings {settings.embedding_provider}")

    results, extraction = run_evaluation(
        settings,
        items,
        configs,
        args.corpus,
        use_judge=not args.no_judge,
        with_extraction=not args.no_extraction,
        retrieval_only=args.retrieval_only,
    )
    run_dir = write_reports(results, extraction, thresholds, args.out)

    print("\n" + f"{'Metric':34}" + "".join(f"{r.name:>18}" for r in results))
    for key, label, kind in METRICS:
        print(f"{label:34}" + "".join(f"{fmt(r.summary.get(key), kind):>18}" for r in results))
    if extraction.get("field_accuracy") is not None:
        print(f"{'Extraction field accuracy':34}{fmt(extraction['field_accuracy'], 'pct'):>18}")
    print(f"\nReport: {run_dir / 'report.md'}")

    gate = {k: v for k, v in thresholds.items() if k in RETRIEVAL_METRICS} if args.retrieval_only else thresholds
    failures = check_thresholds(results[0].summary, gate) if args.limit is None else []
    if results[-1].aborted:
        failures.append(f"run {results[-1].aborted}")
    if results[0].summary["errors"]:
        failures.append(f"{results[0].summary['errors']} question(s) errored")
    print(f"Deploy gate ({results[0].name}): " + ("PASS" if not failures else "FAIL\n  " + "\n  ".join(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
