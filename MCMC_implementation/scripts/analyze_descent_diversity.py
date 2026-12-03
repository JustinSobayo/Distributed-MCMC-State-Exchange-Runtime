#!/usr/bin/env python3
"""Justify PT exploration → faster descent vs equal-resource N-cold.

Primary claim test
------------------
Does PT cold (T=1 label) reach energy threshold E* in fewer rounds / proposals /
wall-seconds than matched multi-cold (exchange OFF)?

Reads paired run dirs with round_metrics.json (+ optional beds/snapshots/).

Reports / plots:
  1. Cold energy (PT) vs mean and best of independent cold chains (baseline)
  2. Time-to-threshold (rounds / proposals / wall_s) for PT, baseline-best, baseline-mean
  3. Multi-threshold scan (optional) for robustness of the claim
  4. Cold-label mobility (PT): hops of the T=1 holder
  5. Optional bed diversity from periodic snapshots

Example (T1.05 four-replica pair already on disk):
  python MCMC_implementation/scripts/analyze_descent_diversity.py \\
    --pt-dir results/four_replica_stancomb_pt_r2000_T1.05 \\
    --baseline-dir results/four_replica_stancomb_baseline_cold_r2000_T1.05match \\
    --thresholds 150000,130000,120000,111000 \\
    --outfile figures/time_to_threshold_T1.05.png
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
    batch = int(
        summary.get("batch_n_iterations")
        or (cfg.get("sampling") or {}).get("batch_n_iterations")
        or 101
    )
    return max(1, batch - 1)  # Niya run(n) → n-1 proposals


def _wall_seconds(rows: list[dict[str, Any]]) -> np.ndarray:
    """Cumulative coordinator wall seconds from per-round t_coord_ms (fallback: zeros)."""
    ms = []
    for r in rows:
        val = r.get("t_coord_ms")
        if val is None:
            compute = r.get("t_compute_ms")
            if isinstance(compute, list) and compute:
                val = float(np.max(compute))
            else:
                val = 0.0
        ms.append(float(val))
    return np.cumsum(np.asarray(ms, dtype=float)) / 1000.0


def _energy_series(summary: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    exchange = bool(summary.get("exchange_enabled"))
    rounds = np.asarray([int(r["round"]) for r in rows], dtype=int)
    E = np.asarray([r["E"] for r in rows], dtype=float)
    n_rep = E.shape[1]
    wall_s = _wall_seconds(rows)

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
            "wall_s": wall_s,
            "E": E,
            "E_focus": e_cold,
            "E_mean": e_cold,
            "E_best": e_cold,
            "cold_ids": cold_ids,
            "cold_hops": hops,
            "unique_cold_workers": int(len({int(x) for x in cold_ids})),
            "n_replicas": n_rep,
        }

    return {
        "exchange": False,
        "rounds": rounds,
        "wall_s": wall_s,
        "E": E,
        "E_focus": E,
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


def _temperature_round_trips(rows: list[dict[str, Any]]) -> tuple[int, list[int]]:
    """Count complete endpoint-to-endpoint-to-endpoint trips by worker state."""
    temperatures = np.asarray([r["T"] for r in rows], dtype=float)
    if temperatures.ndim != 2 or temperatures.shape[0] == 0:
        return 0, []
    cold = float(np.min(temperatures))
    hot = float(np.max(temperatures))
    if np.isclose(cold, hot):
        return 0, [0] * temperatures.shape[1]

    counts: list[int] = []
    for worker in range(temperatures.shape[1]):
        starting_endpoint: str | None = None
        opposite_seen = False
        trips = 0
        for value in temperatures[:, worker]:
            endpoint = (
                "cold"
                if np.isclose(value, cold)
                else "hot"
                if np.isclose(value, hot)
                else None
            )
            if endpoint is None:
                continue
            if starting_endpoint is None:
                starting_endpoint = endpoint
            elif endpoint != starting_endpoint:
                opposite_seen = True
            elif opposite_seen:
                trips += 1
                opposite_seen = False
        counts.append(trips)
    return sum(counts), counts


def _hit_record(
    series: dict[str, Any],
    values: np.ndarray,
    idx: int | None,
    props_per_round: int,
) -> dict[str, Any]:
    if idx is None:
        return {
            "round_index": None,
            "round": None,
            "proposals": None,
            "wall_s": None,
            "hit": False,
        }
    return {
        "round_index": idx,
        "round": int(series["rounds"][idx]),
        "proposals": int((idx + 1) * props_per_round),
        "wall_s": float(series["wall_s"][idx]),
        "hit": True,
    }


def _speedup(baseline_idx: int | None, pt_idx: int | None) -> float | None:
    if baseline_idx is None or pt_idx is None:
        return None
    # idx is 0-based first hit; use (idx+1) so round-0 hits don't explode ratios.
    return float((baseline_idx + 1) / (pt_idx + 1))


def _verdict(speed_best: float | None, speed_mean: float | None) -> str:
    """Human-readable claim outcome for the exploration → time justification."""
    if speed_best is None and speed_mean is None:
        return "inconclusive: threshold not reached by PT and/or baseline"
    if speed_best is not None and speed_best > 1.05:
        return "supported vs baseline-best: PT reaches E* sooner (rounds)"
    if speed_mean is not None and speed_mean > 1.05:
        return "supported vs baseline-mean only: PT beats average cold, not best cold"
    if (speed_best is not None and speed_best < 0.95) or (
        speed_mean is not None and speed_mean < 0.95
    ):
        return "not supported: baseline reaches E* sooner than PT cold"
    return "tie: PT and baseline reach E* in similar rounds"


def _snapshot_rms(run_dir: Path, exchange: bool) -> tuple[np.ndarray, np.ndarray]:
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


def _threshold_row(
    pt: dict[str, Any],
    bl: dict[str, Any],
    threshold: float,
    props: int,
) -> dict[str, Any]:
    pt_hit = _first_hit(pt["E_focus"], threshold)
    bl_best_hit = _first_hit(bl["E_best"], threshold)
    bl_mean_hit = _first_hit(bl["E_mean"], threshold)
    speed_best = _speedup(bl_best_hit, pt_hit)
    speed_mean = _speedup(bl_mean_hit, pt_hit)
    return {
        "threshold": threshold,
        "pt": _hit_record(pt, pt["E_focus"], pt_hit, props),
        "baseline_best": _hit_record(bl, bl["E_best"], bl_best_hit, props),
        "baseline_mean": _hit_record(bl, bl["E_mean"], bl_mean_hit, props),
        "speedup_vs_baseline_best": speed_best,
        "speedup_vs_baseline_mean": speed_mean,
        "verdict": _verdict(speed_best, speed_mean),
    }


def analyze(
    pt_dir: Path,
    baseline_dir: Path,
    threshold: float | None,
    thresholds: list[float] | None,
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
    if pt["n_replicas"] != bl["n_replicas"]:
        raise ValueError(
            f"replica count mismatch: PT={pt['n_replicas']} baseline={bl['n_replicas']}"
        )

    props = _batch_proposals(pt_sum)
    primary = float(np.median(bl["E"][-1])) if threshold is None else float(threshold)

    scan_values: list[float] = []
    if thresholds:
        scan_values.extend(float(x) for x in thresholds)
    if primary not in scan_values:
        scan_values.insert(0, primary)
    # unique, keep order
    seen: set[float] = set()
    ordered: list[float] = []
    for t in scan_values:
        if t not in seen:
            seen.add(t)
            ordered.append(t)

    primary_row = _threshold_row(pt, bl, primary, props)
    scan = [_threshold_row(pt, bl, t, props) for t in ordered]
    round_trips, round_trips_by_worker = _temperature_round_trips(pt_rows)

    report: dict[str, Any] = {
        "claim": (
            "PT cold reaches energy threshold E* in fewer rounds/proposals/wall-seconds "
            "than equal-resource N-cold (exchange OFF)."
        ),
        "pt_dir": str(pt_dir),
        "baseline_dir": str(baseline_dir),
        "n_replicas": int(pt["n_replicas"]),
        "proposals_per_round": props,
        "threshold": primary,
        "pt_time_to_threshold": primary_row["pt"],
        "baseline_best_time_to_threshold": primary_row["baseline_best"],
        "baseline_mean_time_to_threshold": primary_row["baseline_mean"],
        "speedup_vs_baseline_best": primary_row["speedup_vs_baseline_best"],
        "speedup_vs_baseline_mean": primary_row["speedup_vs_baseline_mean"],
        "verdict": primary_row["verdict"],
        "threshold_scan": scan,
        "pt_final_cold_energy": float(pt["E_focus"][-1]),
        "baseline_final_best": float(bl["E_best"][-1]),
        "baseline_final_mean": float(bl["E_mean"][-1]),
        "pt_cold_hops": int(pt["cold_hops"]),
        "pt_unique_cold_workers": int(pt["unique_cold_workers"]),
        "pt_cold_hop_rate": float(pt["cold_hops"] / max(1, len(pt["rounds"]) - 1)),
        "pt_temperature_round_trips": round_trips,
        "pt_temperature_round_trips_by_worker": round_trips_by_worker,
        "pt_total_wall_s": float(pt["wall_s"][-1]) if len(pt["wall_s"]) else None,
        "baseline_total_wall_s": float(bl["wall_s"][-1]) if len(bl["wall_s"]) else None,
    }

    pt_snap_r, pt_snap_rms = _snapshot_rms(pt_dir, exchange=True)
    bl_snap_r, bl_snap_rms = _snapshot_rms(baseline_dir, exchange=False)
    report["pt_snapshot_mean_step_rms"] = (
        float(np.mean(pt_snap_rms)) if len(pt_snap_rms) else None
    )
    report["baseline_snapshot_mean_step_rms"] = (
        float(np.mean(bl_snap_rms)) if len(bl_snap_rms) else None
    )

    outfile.parent.mkdir(parents=True, exist_ok=True)
    n_cold = bl["n_replicas"]
    fig, axes = plt.subplots(2, 1, figsize=(9.5, 7.5), sharex=False)

    ax = axes[0]
    ax.plot(
        bl["rounds"],
        bl["E_mean"],
        color="#888888",
        lw=1.6,
        label=f"baseline mean ({n_cold}× cold)",
    )
    ax.plot(bl["rounds"], bl["E_best"], color="#1f77b4", lw=1.4, label="baseline best")
    ax.plot(pt["rounds"], pt["E_focus"], color="#d62728", lw=1.8, label="PT cold (T=1)")
    ax.axhline(primary, color="0.35", ls="--", lw=1.0, label=f"E*={primary:.4g}")
    for series, hit, color in (
        (pt, primary_row["pt"], "#d62728"),
        (bl, primary_row["baseline_best"], "#1f77b4"),
        (bl, primary_row["baseline_mean"], "#888888"),
    ):
        idx = hit["round_index"]
        if idx is not None:
            ax.axvline(int(series["rounds"][idx]), color=color, ls=":", lw=1.0, alpha=0.7)
    ax.set_ylabel("energy E")
    ax.set_xlabel("round")
    ax.set_title("Time-to-threshold: PT cold vs equal-resource N-cold")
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
        "PT exploration → time-to-E* justification"
        + (f"  |  speedup vs mean ≈ {speed:.2f}×" if speed is not None else "")
        + f"\n{report['verdict']}",
        fontsize=11,
    )
    fig.tight_layout()
    fig.savefig(outfile, dpi=160)
    plt.close(fig)

    report_path = outfile.with_suffix(".json")
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    return report


def _parse_thresholds(raw: str | None) -> list[float] | None:
    if not raw:
        return None
    out = []
    for part in raw.split(","):
        part = part.strip()
        if part:
            out.append(float(part))
    return out or None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pt-dir", type=Path, required=True)
    parser.add_argument("--baseline-dir", type=Path, required=True)
    parser.add_argument(
        "--threshold",
        type=float,
        default=None,
        help="primary E* (default: median of baseline final replica energies)",
    )
    parser.add_argument(
        "--thresholds",
        type=str,
        default=None,
        help="comma-separated E* scan, e.g. 150000,130000,120000,111000",
    )
    parser.add_argument(
        "--outfile",
        type=Path,
        default=REPO_ROOT / "figures" / "time_to_threshold.png",
    )
    args = parser.parse_args()
    report = analyze(
        args.pt_dir.resolve(),
        args.baseline_dir.resolve(),
        args.threshold,
        _parse_thresholds(args.thresholds),
        args.outfile.resolve(),
    )
    print(json.dumps(report, indent=2))
    print(f"wrote {args.outfile}")
    print(f"wrote {args.outfile.with_suffix('.json')}")
    print(f"VERDICT: {report['verdict']}")


if __name__ == "__main__":
    main()
