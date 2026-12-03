from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "MCMC_implementation" / "scripts"))

from report_platform_wallclock import report  # noqa: E402


def _write_run(path: Path, *, exchange: bool, wall_ms: float) -> None:
    path.mkdir()
    (path / "summary.json").write_text(
        json.dumps(
            {
                "exchange_enabled": exchange,
                "replicas": 2,
                "science": {"backend": "cpu"},
            }
        )
    )
    (path / "round_metrics.json").write_text(
        json.dumps([{"E": [1.0, 2.0], "t_coord_ms": wall_ms}])
    )


def test_report_describes_pt_slowdown_without_negative_reduction(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline"
    pt = tmp_path / "pt"
    _write_run(baseline, exchange=False, wall_ms=1000.0)
    _write_run(pt, exchange=True, wall_ms=1250.0)

    result = report(baseline, pt)

    assert result["reduction_pct"] == -25.0
    assert result["saved_s"] == -0.25
    assert result["resume_number_line"].startswith("Increased wall-clock 25.0%")
