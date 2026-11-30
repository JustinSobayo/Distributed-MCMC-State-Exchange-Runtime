#!/usr/bin/env python3
"""Laloy-style PT vs multi-cold diagnostics: faster descent + exploration diversity.

Reads paired run dirs with round_metrics.json (+ optional beds/snapshots/).

Reports / plots:
  1. Cold energy (PT) vs mean and best of independent cold chains (baseline)
  2. Time-to-threshold (rounds / proposals) for PT cold, baseline-best, baseline-mean
  3. Cold-label mobility (PT only): how often the T=1 holder changes
  4. Optional bed diversity: consecutive cold-bed RMS from periodic snapshots

Example:
  python MCMC_implementation/scripts/analyze_descent_diversity.py \\
    --pt-dir results/four_replica_stancomb_pt_descent_r2000 \\
    --baseline-dir results/four_replica_stancomb_baseline_cold_descent_r2000 \\
    --outfile figures/laloy_descent_diversity.png
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_rows(run_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    summary = json.loads((run_dir / "summary.json").read_text())
    path = run_dir / "round_metrics.json"
    if not path.is_file():
        raise FileNotFoundError(f"missing round_metrics.json under {run_dir}")
    rows = json.loads(path.read_text())
    if not rows:
        raise ValueError(f"empty round_metrics in {run_dir}")
    return summary, rows


def _batch_proposals(summary: dict[str, Any]) -> int:
    cfg = summary.get("resolved_config") or {}
    batch = int(((cfg.get("sampling") or {}).get("batch_n_iterations") or 101))
    return max(1, batch - 1)  # Niya run(n) → n-1 proposals


def _energy_series(summary: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    exchange = bool(summary.get("exchange_enabled"))
    rounds = np.asarray([int(r["round"]) for r in rows], dtype=int)
    E = np.asarray([r["E"] for r in rows], dtype=float)
    n_rep = E.shape[1]

    if exchange:
        e_cold = np.empty(len(rows), dtype=float)
        cold_ids = np.empty(len(rows), dtype=object)
        for i, r in enumerate(rows):
            ci = r.get("cold_worker")
            if ci is None:
                temps = r.get("T") or []
                matches = [j for j, t in enumerate(temps) if abs(float(t) - 1.0) < 1e-9]
                ci = matches[0] if matches else 0
            ci = int(ci)
            cold_ids[i] = ci
            e_cold[i] = float(E[i, ci])
        hops = int(np.sum(cold_ids[1:] != cold_ids[:-1])) if len(cold_ids) > 1 else 0
        return {
            "exchange": True,
            "rounds": rounds,
            "E": E,
            "E_focus": e_cold,
            "E_mean": e_cold,  # single cold trajectory
            "E_best": e_cold,
            "cold_ids": cold_ids,
            "cold_hops": hops,
            "unique_cold_workers": int(len({int(x) for x in cold_ids})),
            "n_replicas": n_rep,
        }

    # Multi-cold: each column is an independent T=1 chain.
    return {
        "exchange": False,
        "rounds": rounds,
        "E": E,
        "E_focus": E,  # all chains
        "E_mean": np.mean(E, axis=1),
        "E_best": np.min(E, axis=1),
        "cold_ids": None,
        "cold_hops": 0,
        "unique_cold_workers": n_rep,
        "n_replicas": n_rep,
    }


def _first_hit(values: np.ndarray, threshold: float) -> int | None:
    hits = np.where(values <= threshold)[0]
    return int(hits[0]) if len(hits) else None


def _snapshot_rms(run_dir: Path, exchange: bool) -> tuple[np.ndarray, np.ndarray]:
    """Consecutive snapshot RMS distance for cold (PT) or mean across replicas (baseline)."""
    snap_dir = run_dir / "beds" / "snapshots"
    index_path = snap_dir / "index.jsonl"
    if not index_path.is_file():
        return np.asarray([]), np.asarray([])

    entries = [json.loads(line) for line in index_path.read_text().splitlines() if line.strip()]
    if len(entries) < 2:
        return np.asarray([]), np.asarray([])

    rounds: list[int] = []
    rms: list[float] = []
    prev_beds: dict[str, np.ndarray] | None = None
    for entry in entries:
        beds: dict[str, np.ndarray] = {}
        for key, path in (entry.get("paths") or {}).items():
            beds[key] = np.load(path)
        if prev_beds is not None:
            dists = []
            for key, bed in beds.items():
                if key in prev_beds and prev_beds[key].shape == bed.shape:
                    d = bed.astype(np.float64) - prev_beds[key].astype(np.float64)
                    dists.append(float(np.sqrt(np.mean(d * d))))
            if dists:
                rounds.append(int(entry["round"]))
                rms.append(float(np.mean(dists)))
        prev_beds = beds
    return np.asarray(rounds, dtype=int), np.asarray(rms, dtype=float)


def analyze(
    pt_dir: Path,
    baseline_dir: Path,
    threshold: float | None,
    outfile: Path,
) -> dict[str, Any]:
    pt_sum, pt_rows = _load_rows(pt_dir)
    bl_sum, bl_rows = _load_rows(baseline_dir)
    pt = _energy_series(pt_sum, pt_rows)
    bl = _energy_series(bl_sum, bl_rows)
    if not pt["exchange"]:
        raise ValueError(f"--pt-dir must be an exchange-on run; got {pt_dir}")
    if bl["exchange"]:
        raise ValueError(f"--baseline-dir must be exchange-off multi-cold; got {baseline_dir}")

    # Default threshold: median of final baseline replica energies (reachable but not trivial).
    if threshold is None:
        threshold = float(np.median(bl["E"][-1]))

    props = _batch_proposals(pt_sum)
    pt_hit = _first_hit(pt["E_focus"], threshold)
    bl_best_hit = _first_hit(bl["E_best"], threshold)
    bl_mean_hit = _first_hit(bl["E_mean"], threshold)

    # Use index into series (0-based round index from metrics).
    report = {
        "threshold": threshold,
        "proposals_per_round": props,
        "pt_time_to_threshold": {
            "round_index": pt_hit,
            "proposals": None if pt_hit is None else int(pt_hit * props),
        },
        "baseline_best_time_to_threshold": {
            "round_index": bl_best_hit,
            "proposals": None if bl_best_hit is None else int(bl_best_hit * props),
        },
        "baseline_mean_time_to_threshold": {
            "round_index": bl_mean_hit,
            "proposals": None if bl_mean_hit is None else int(bl_mean_hit * props),
        },
        "pt_final_cold_energy": float(pt["E_focus"][-1]),
        "baseline_final_best": float(bl["E_best"][-1]),
        "baseline_final_mean": float(bl["E_mean"][-1]),
        "pt_cold_hops": int(pt["cold_hops"]),
        "pt_unique_cold_workers": int(pt["unique_cold_workers"]),
        "pt_cold_hop_rate": float(pt["cold_hops"] / max(1, len(pt["rounds"]) - 1)),
    }

    # Speedup vs mean (Laloy-style headline when both hit).
    if pt_hit is not None and bl_mean_hit is not None and pt_hit > 0:
        report["speedup_vs_baseline_mean"] = float(bl_mean_hit / pt_hit)
    else:
        report["speedup_vs_baseline_mean"] = None
    if pt_hit is not None and bl_best_hit is not None and pt_hit > 0:
        report["speedup_vs_baseline_best"] = float(bl_best_hit / pt_hit)
    else:
        report["speedup_vs_baseline_best"] = None

    pt_snap_r, pt_snap_rms = _snapshot_rms(pt_dir, exchange=True)
    bl_snap_r, bl_snap_rms = _snapshot_rms(baseline_dir, exchange=False)
    report["pt_snapshot_mean_step_rms"] = (
        float(np.mean(pt_snap_rms)) if len(pt_snap_rms) else None
    )
    report["baseline_snapshot_mean_step_rms"] = (
        float(np.mean(bl_snap_rms)) if len(bl_snap_rms) else None
    )

    outfile.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 1, figsize=(9.5, 7.5), sharex=False)

    ax = axes[0]
    ax.plot(bl["rounds"], bl["E_mean"], color="#888888", lw=1.6, label="baseline mean (4 cold)")
    ax.plot(bl["rounds"], bl["E_best"], color="#1f77b4", lw=1.4, label="baseline best")
    ax.plot(pt["rounds"], pt["E_focus"], color="#d62728", lw=1.8, label="PT cold")
    ax.axhline(threshold, color="0.35", ls="--", lw=1.0, label=f"threshold={threshold:.4g}")
    for idx, color, name in (
        (pt_hit, "#d62728", "PT hit"),
        (bl_best_hit, "#1f77b4", "best hit"),
        (bl_mean_hit, "#888888", "mean hit"),
    ):
        if idx is not None:
            ax.axvline(idx, color=color, ls=":", lw=1.0, alpha=0.7)
    ax.set_ylabel("energy")
    ax.set_title("Faster descent: PT cold vs equal-resource multi-cold")
    ax.legend(loc="best", fontsize=8)
    ax.grid(True, alpha=0.25)

    ax = axes[1]
    if len(pt_snap_rms) or len(bl_snap_rms):
        if len(bl_snap_rms):
            ax.plot(bl_snap_r, bl_snap_rms, "o-", color="#1f77b4", ms=3, label="baseline bed step RMS")
        if len(pt_snap_rms):
            ax.plot(pt_snap_r, pt_snap_rms, "o-", color="#d62728", ms=3, label="PT cold bed step RMS")
        ax.set_ylabel("bed RMS (consecutive snapshots)")
        ax.set_xlabel("round")
        ax.set_title("Exploration diversity (needs save_beds_every_rounds snapshots)")
        ax.legend(loc="best", fontsize=8)
    else:
        # Mobility proxy when snapshots are absent (works on older runs).
        cold = np.asarray(pt["cold_ids"], dtype=float)
        ax.step(pt["rounds"], cold, where="post", color="#d62728", lw=1.4)
        ax.set_ylabel("cold worker id")
        ax.set_xlabel("round")
        ax.set_title(
            f"Exploration proxy: cold-label mobility "
            f"(hops={pt['cold_hops']}, unique={pt['unique_cold_workers']})"
        )
        ax.set_yticks(range(pt["n_replicas"]))
    ax.grid(True, alpha=0.25)

    speed = report["speedup_vs_baseline_mean"]
    fig.suptitle(
        "Laloy-style PT diagnostics"
        + (f"  |  speedup vs mean ≈ {speed:.2f}×" if speed is not None else "  |  threshold not dual-hit"),
        fontsize=11,
    )
    fig.tight_layout()
    fig.savefig(outfile, dpi=160)
    plt.close(fig)

    report_path = outfile.with_suffix(".json")
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pt-dir", type=Path, required=True)
    parser.add_argument("--baseline-dir", type=Path, required=True)
    parser.add_argument(
        "--threshold",
        type=float,
        default=None,
        help="energy threshold for time-to-hit (default: median of baseline final replica energies)",
    )
    parser.add_argument(
        "--outfile",
        type=Path,
        default=REPO_ROOT / "figures" / "laloy_descent_diversity.png",
    )
    args = parser.parse_args()
    report = analyze(args.pt_dir.resolve(), args.baseline_dir.resolve(), args.threshold, args.outfile.resolve())
    print(json.dumps(report, indent=2))
    print(f"wrote {args.outfile}")
    print(f"wrote {args.outfile.with_suffix('.json')}")


if __name__ == "__main__":
    main()
