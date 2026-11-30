"""Side-by-side cold-bed topography for two PT ladder runs (poster right panel)."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_cold_bed(run_dir: Path) -> np.ndarray:
    cold = run_dir / "beds" / "cold_bed.npy"
    if cold.is_file():
        return np.load(cold)
    # Fallback: pick the replica listed as cold in manifest / summary.
    manifest = run_dir / "beds" / "manifest.json"
    if manifest.is_file():
        import json

        meta = json.loads(manifest.read_text())
        cold_path = meta.get("cold_bed")
        if cold_path and Path(cold_path).is_file():
            return np.load(cold_path)
        rid = meta.get("cold_worker")
        if rid is not None:
            path = run_dir / "beds" / f"replica_{rid}_bed.npy"
            if path.is_file():
                return np.load(path)
    raise FileNotFoundError(
        f"No cold bed under {run_dir / 'beds'}. Re-run PT with logging.save_beds: true."
    )


def plot_pair(
    *,
    dead_dir: Path,
    dense_dir: Path,
    outfile: Path,
    vmin: float = -2000.0,
    vmax: float = 2000.0,
    dead_label: str = "Sparse ladder T∈[1, 1.35]\ncold bed",
    dense_label: str = "Dense ladder T∈[1, 1.05]\ncold bed",
) -> Path:
    dead = _load_cold_bed(dead_dir)
    dense = _load_cold_bed(dense_dir)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.8), constrained_layout=True)
    for ax, bed, title in (
        (axes[0], dead, dead_label),
        (axes[1], dense, dense_label),
    ):
        im = ax.imshow(bed, origin="lower", cmap="terrain", vmin=vmin, vmax=vmax)
        ax.set_title(title, fontsize=11)
        ax.set_xticks([])
        ax.set_yticks([])
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="Bed elevation [m]")
    fig.suptitle("PT cold-label topography (equal resource, final round)", fontsize=12)
    outfile.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(outfile, dpi=200, bbox_inches="tight")
    fig.savefig(outfile.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)
    return outfile


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dead-dir",
        type=Path,
        default=REPO_ROOT / "results" / "four_replica_stancomb_pt_r2000_T1.35",
    )
    parser.add_argument(
        "--dense-dir",
        type=Path,
        default=REPO_ROOT / "results" / "four_replica_stancomb_pt_r2000_T1.05",
    )
    parser.add_argument(
        "--outfile",
        type=Path,
        default=REPO_ROOT / "assets" / "poster" / "pt_cold_beds_dead_vs_dense.png",
    )
    args = parser.parse_args(argv)
    out = plot_pair(dead_dir=args.dead_dir, dense_dir=args.dense_dir, outfile=args.outfile)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
