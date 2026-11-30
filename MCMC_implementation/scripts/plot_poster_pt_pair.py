#!/usr/bin/env python3
"""Poster-friendly PT ladder figures with an easy-to-read encoding.

Instead of 4 overlapping temperature step-lines (hard to follow on a poster),
each figure uses:
  1) Cold-label trajectory — which worker currently holds T=1
  2) Cumulative swap acceptance — ladder health vs ~0.23 target

Also writes a single side-by-side comparison figure for the poster center.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from plot_four_replica_stancomb import load_run  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


def _cold_worker_series(run: dict) -> np.ndarray:
    """Replica id holding T≈1 each round (falls back to load_run cold_idx)."""
    return np.asarray(run["cold_idx"], dtype=float)


def _temps_label(run: dict) -> str:
    temps0 = run["summary"].get("temperatures_initial") or []
    return str(list(temps0))


def plot_single_ladder(
    run: dict,
    *,
    title: str,
    outfile: Path,
    burnin_round: int = 400,
    color: str = "#1f77b4",
) -> Path:
    rounds = np.asarray(run["rounds"], dtype=float)
    cold = _cold_worker_series(run)
    cum = np.asarray(run["a_swap_cum_events"], dtype=float)
    a_swap = run["summary"].get("a_swap")
    n_rep = run["n_replicas"]

    fig, axes = plt.subplots(2, 1, figsize=(10.5, 6.8), sharex=True, constrained_layout=True)

    ax = axes[0]
    ax.axvspan(burnin_round, rounds[-1], color="0.88", alpha=0.5, zorder=0)
    ax.step(rounds, cold, where="post", color=color, lw=3.2)
    # mark accepted-swap rounds lightly
    for rd in run["swap_rounds"]:
        ax.axvline(rd, color=color, alpha=0.12, lw=1.0, zorder=1)
    ax.set_ylabel("Worker holding T = 1", fontsize=14)
    ax.set_yticks(list(range(n_rep)))
    ax.set_ylim(-0.4, n_rep - 0.6)
    ax.tick_params(labelsize=12)
    ax.set_title(title, fontsize=16, pad=8)
    ax.grid(True, axis="x", alpha=0.25)

    ax = axes[1]
    ax.axvspan(burnin_round, rounds[-1], color="0.88", alpha=0.5, zorder=0)
    ax.plot(rounds, cum, color="#8c564b", lw=3.4, label="cumulative a_swap")
    ax.axhline(0.234, color="0.35", ls=":", lw=2.0, label="~0.23 target")
    ax.set_xlabel("Round", fontsize=14)
    ax.set_ylabel("Swap acceptance", fontsize=14)
    ax.set_ylim(-0.02, max(0.55, float(np.nanmax(cum)) * 1.15))
    ax.tick_params(labelsize=12)
    ax.legend(loc="upper right", fontsize=12, frameon=True)
    ax.grid(True, alpha=0.25)

    a_txt = f"{a_swap:.3f}" if isinstance(a_swap, (int, float)) else "n/a"
    fig.suptitle(f"T = {_temps_label(run)}   |   a_swap = {a_txt}", fontsize=13, y=1.02)

    outfile = Path(outfile)
    outfile.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(outfile, dpi=200, bbox_inches="tight")
    fig.savefig(outfile.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)
    return outfile


def plot_side_by_side(
    dead: dict,
    dense: dict,
    *,
    outfile: Path,
    burnin_round: int = 400,
) -> Path:
    """One poster figure: dead vs dense, same two encodings."""
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 7.0), sharex="col", constrained_layout=True)

    specs = [
        (axes[0, 0], axes[1, 0], dead, "#d62728", "Dead ladder (sparse / hot)"),
        (axes[0, 1], axes[1, 1], dense, "#2ca02c", "Dense cold ladder"),
    ]
    for ax_t, ax_s, run, color, label in specs:
        rounds = np.asarray(run["rounds"], dtype=float)
        cold = _cold_worker_series(run)
        cum = np.asarray(run["a_swap_cum_events"], dtype=float)
        a_swap = run["summary"].get("a_swap")
        n_rep = run["n_replicas"]

        ax_t.axvspan(burnin_round, rounds[-1], color="0.88", alpha=0.5, zorder=0)
        ax_t.step(rounds, cold, where="post", color=color, lw=3.0)
        for rd in run["swap_rounds"]:
            ax_t.axvline(rd, color=color, alpha=0.10, lw=0.9)
        ax_t.set_title(label, fontsize=14)
        ax_t.set_ylabel("Worker @ T=1", fontsize=12)
        ax_t.set_yticks(list(range(n_rep)))
        ax_t.set_ylim(-0.4, n_rep - 0.6)
        ax_t.tick_params(labelsize=11)
        ax_t.grid(True, axis="x", alpha=0.25)
        a_txt = f"{a_swap:.3f}" if isinstance(a_swap, (int, float)) else "n/a"
        ax_t.text(
            0.02,
            0.95,
            f"a_swap={a_txt}",
            transform=ax_t.transAxes,
            va="top",
            fontsize=12,
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="white", alpha=0.85),
        )

        ax_s.axvspan(burnin_round, rounds[-1], color="0.88", alpha=0.5, zorder=0)
        ax_s.plot(rounds, cum, color="#8c564b", lw=3.0)
        ax_s.axhline(0.234, color="0.35", ls=":", lw=1.8)
        ax_s.set_xlabel("Round", fontsize=12)
        ax_s.set_ylabel("Cumulative a_swap", fontsize=12)
        ax_s.set_ylim(-0.02, 0.6)
        ax_s.tick_params(labelsize=11)
        ax_s.grid(True, alpha=0.25)

    fig.suptitle(
        "Temperature exchange health: who holds T=1, and how often swaps succeed",
        fontsize=15,
        y=1.02,
    )
    outfile = Path(outfile)
    outfile.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(outfile, dpi=200, bbox_inches="tight")
    fig.savefig(outfile.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)
    return outfile


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dead-dir",
        type=Path,
        default=REPO_ROOT / "benchmarks" / "four_replica_stancomb_pt_r2000_T1.35",
    )
    parser.add_argument(
        "--dense-dir",
        type=Path,
        default=REPO_ROOT / "benchmarks" / "four_replica_stancomb_pt_r2000_T1.05",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPO_ROOT / "assets" / "poster",
    )
    parser.add_argument("--burnin-round", type=int, default=400)
    args = parser.parse_args()

    dead = load_run(args.dead_dir)
    dense = load_run(args.dense_dir)

    out_dead = plot_single_ladder(
        dead,
        title="Dead ladder — cold label barely moves after early rounds",
        outfile=args.output_dir / "pt_dead_ladder_T1.35.png",
        burnin_round=args.burnin_round,
        color="#d62728",
    )
    out_dense = plot_single_ladder(
        dense,
        title="Dense cold ladder — cold label keeps switching workers",
        outfile=args.output_dir / "pt_dense_ladder_T1.05.png",
        burnin_round=args.burnin_round,
        color="#2ca02c",
    )
    out_cmp = plot_side_by_side(
        dead,
        dense,
        outfile=args.output_dir / "pt_ladder_compare_dead_vs_dense.png",
        burnin_round=args.burnin_round,
    )
    print(f"wrote {out_dead}")
    print(f"wrote {out_dense}")
    print(f"wrote {out_cmp}")
    print(
        f"dead a_swap={dead['summary'].get('a_swap')}  "
        f"dense a_swap={dense['summary'].get('a_swap')}"
    )


if __name__ == "__main__":
    main()
