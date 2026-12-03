#!/usr/bin/env python3
"""Report equal-budget platform wall-clock: N-cold vs PT (C++ or Python coordinator).

Measurement
-----------
Wall seconds = sum over rounds of ``t_coord_ms`` / 1000 from ``round_metrics.json``.
Each ``t_coord_ms`` is the coordinator's per-round elapsed time (barrier wait on
workers + TCP status/commands + optional swaps), recorded by the control plane.

This is *not* Slurm ``Elapsed`` from ``sacct``. Prefer this metric for equal-
proposal comparisons on the same node.

Example:
  python MCMC_implementation/scripts/report_platform_wallclock.py \\
    --baseline-dir results/six_replica_stancomb_baseline_cold_r400_T1.12match_cpp \\
    --pt-dir results/six_replica_stancomb_pt_r400_T1.12_cpp
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _load(run_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    summary_path = run_dir / "summary.json"
    metrics_path = run_dir / "round_metrics.json"
    if not summary_path.is_file():
        raise FileNotFoundError(f"missing {summary_path}")
    if not metrics_path.is_file():
        raise FileNotFoundError(f"missing {metrics_path}")
    summary = json.loads(summary_path.read_text())
    rows = json.loads(metrics_path.read_text())
    if not rows:
        raise ValueError(f"empty round_metrics in {run_dir}")
    return summary, rows


def _wall_s(rows: list[dict[str, Any]]) -> float:
    total_ms = 0.0
    missing = 0
    for row in rows:
        val = row.get("t_coord_ms")
        if val is None:
            missing += 1
            continue
        total_ms += float(val)
    if missing:
        raise ValueError(f"{missing} rounds missing t_coord_ms (cannot claim wall clock)")
    return total_ms / 1000.0


def _n_replicas(summary: dict[str, Any], rows: list[dict[str, Any]]) -> int:
    cfg = summary.get("resolved_config") or {}
    sampling = cfg.get("sampling") or {}
    if sampling.get("replicas") is not None:
        return int(sampling["replicas"])
    e0 = rows[0].get("E")
    if isinstance(e0, list):
        return len(e0)
    return int(summary.get("replicas") or 0)


def _backend(summary: dict[str, Any]) -> str:
    science = summary.get("science") or {}
    if science.get("backend"):
        return str(science["backend"])
    config = summary.get("resolved_config") or {}
    return str((config.get("science") or {}).get("backend") or "unknown")


def report(baseline_dir: Path, pt_dir: Path) -> dict[str, Any]:
    bl_sum, bl_rows = _load(baseline_dir)
    pt_sum, pt_rows = _load(pt_dir)

    if bool(bl_sum.get("exchange_enabled")):
        raise ValueError(f"baseline must be exchange OFF: {baseline_dir}")
    if not bool(pt_sum.get("exchange_enabled")):
        raise ValueError(f"pt must be exchange ON: {pt_dir}")

    bl_n = _n_replicas(bl_sum, bl_rows)
    pt_n = _n_replicas(pt_sum, pt_rows)
    if bl_n != pt_n:
        raise ValueError(f"replica mismatch: baseline={bl_n} pt={pt_n}")
    if len(bl_rows) != len(pt_rows):
        raise ValueError(
            f"round count mismatch: baseline={len(bl_rows)} pt={len(pt_rows)} "
            "(equal-budget wall compare requires matched rounds)"
        )
    bl_backend, pt_backend = _backend(bl_sum), _backend(pt_sum)
    if bl_backend != pt_backend:
        raise ValueError(f"backend mismatch: baseline={bl_backend} pt={pt_backend}")

    bl_wall = _wall_s(bl_rows)
    pt_wall = _wall_s(pt_rows)
    saved = bl_wall - pt_wall
    pct = (100.0 * saved / bl_wall) if bl_wall > 0 else None
    if pct is None:
        result_line = None
    elif pct >= 0:
        result_line = (
            f"Reduced wall-clock {pct:.1f}% "
            f"({bl_wall:.1f}s → {pt_wall:.1f}s) vs equal-resource "
            f"{bl_n}-chain baseline under matched proposal budget."
        )
    else:
        result_line = (
            f"Increased wall-clock {-pct:.1f}% "
            f"({bl_wall:.1f}s → {pt_wall:.1f}s) vs equal-resource "
            f"{bl_n}-chain baseline under matched proposal budget."
        )

    out = {
        "measurement": (
            "sum(t_coord_ms)/1000 over equal rounds; coordinator round wall "
            "(worker barrier + TCP control/swaps)"
        ),
        "baseline_dir": str(baseline_dir),
        "pt_dir": str(pt_dir),
        "n_replicas": bl_n,
        "rounds": len(bl_rows),
        "backend": bl_backend,
        "baseline_wall_s": round(bl_wall, 3),
        "pt_wall_s": round(pt_wall, 3),
        "saved_s": round(saved, 3),
        "reduction_pct": None if pct is None else round(pct, 2),
        "baseline_exchange_enabled": bool(bl_sum.get("exchange_enabled")),
        "pt_exchange_enabled": bool(pt_sum.get("exchange_enabled")),
        "resume_number_line": result_line,
    }
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-dir", type=Path, required=True)
    parser.add_argument("--pt-dir", type=Path, required=True)
    parser.add_argument(
        "--outfile",
        type=Path,
        default=None,
        help="optional JSON path (default: print only)",
    )
    args = parser.parse_args()
    result = report(args.baseline_dir.resolve(), args.pt_dir.resolve())
    text = json.dumps(result, indent=2)
    print(text)
    if args.outfile is not None:
        args.outfile.parent.mkdir(parents=True, exist_ok=True)
        args.outfile.write_text(text + "\n")
        print(f"wrote {args.outfile}")
    if result.get("resume_number_line"):
        print()
        print("RESUME_LINE:")
        print(result["resume_number_line"])
        print()
        if result["reduction_pct"] >= 0:
            print(
                "IMPACT (plain language): the same MCMC workload finished faster; "
                "the distributed coordinator/worker runtime completed the matched "
                f"{result['n_replicas']}-replica job with less elapsed coordinator time "
                f"({result['baseline_wall_s']}s down to {result['pt_wall_s']}s)."
            )
        else:
            print(
                "IMPACT (plain language): the PT workload finished slower than the "
                "matched independent-chain control, so this run does not support a "
                f"platform speedup ({result['baseline_wall_s']}s up to "
                f"{result['pt_wall_s']}s)."
            )


if __name__ == "__main__":
    main()
