"""Deploy gate: full golden-set evaluation against the configured real providers.

RUN_EVAL=1 pytest tests/eval -m eval -s
"""

import json
import os
from pathlib import Path

import pytest

from app.config import Settings
from evals.dataset import load_dataset
from evals.report import check_thresholds, write_reports
from evals.runner import run_evaluation

pytestmark = [
    pytest.mark.eval,
    pytest.mark.skipif(os.getenv("RUN_EVAL") != "1", reason="set RUN_EVAL=1 to run the golden-set evaluation"),
]

ROOT = Path(__file__).resolve().parents[2]


def test_golden_set_meets_thresholds():
    settings = Settings()
    settings.validate_keys()
    thresholds = json.loads((ROOT / "evals" / "thresholds.json").read_text())
    results, extraction = run_evaluation(settings, load_dataset(), [os.getenv("EVAL_CONFIG", "hybrid")])
    run_dir = write_reports(results, extraction, thresholds, ROOT / "output" / "eval")
    summary = results[0].summary
    failures = check_thresholds(summary, thresholds)
    assert summary["errors"] == 0, f"{summary['errors']} questions errored; see {run_dir}"
    assert not failures, f"Thresholds failed: {failures}; see {run_dir / 'report.md'}"
