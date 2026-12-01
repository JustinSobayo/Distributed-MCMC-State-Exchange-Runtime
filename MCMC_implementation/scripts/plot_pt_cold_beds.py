"""Side-by-side PT cold beds in Bakari / TopographyMCMC style (gist_earth + hillshade)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LightSource, Normalize
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_cold_bed(run_dir: Path) -> np.ndarray:
    cold = run_dir / "beds" / "cold_bed.npy"
    if cold.is_file():
        return np.load(cold)
    manifest = run_dir / "beds" / "manifest.json"
    if manifest.is_file():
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


def _extent_from_csv(data_csv: Path | None) -> tuple[float, float, float, float] | None:
    if data_csv is None or not data_csv.is_file():
        return None
    df = pd.read_csv(data_csv, usecols=["x", "y"])
    return float(df.x.min()), float(df.x.max()), float(df.y.min()), float(df.y.max())


def _shade_rgb(bed: np.ndarray, *, vmin: float, vmax: float) -> np.ndarray:
    """Same recipe as TopographyMCMC Visualizations.ipynb."""
    norm = Normalize(vmin=vmin, vmax=vmax)
    cmap = plt.cm.gist_earth
    ls = LightSource(azdeg=315, altdeg=45)
    rgba = ls.shade_rgb(cmap(norm(bed)), -bed, blend_mode="overlay")
    return (np.clip(rgba[..., :3], 0, 1) * 255).astype(np.uint8)


def _colorbar_strip(height: int, *, vmin: float, vmax: float, width: int = 28) -> np.ndarray:
    norm = Normalize(vmin=vmin, vmax=vmax)
    ramp = np.linspace(vmax, vmin, height).reshape(height, 1)
    ramp = np.repeat(ramp, width, axis=1)
    rgba = plt.cm.gist_earth(norm(ramp))
    return (np.clip(rgba[..., :3], 0, 1) * 255).astype(np.uint8)


def _load_font(size: int, *, bold: bool = False) -> ImageFont.ImageFont:
    candidates = []
    if bold:
        candidates.extend(
            [
                r"C:\Windows\Fonts\arialbd.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "arialbd.ttf",
            ]
        )
    candidates.extend(
        [
            r"C:\Windows\Fonts\arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "arial.ttf",
        ]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def plot_pair(
    *,
    dead_dir: Path,
    dense_dir: Path,
    outfile: Path,
    vmin: float = -2000.0,
    vmax: float = 2000.0,
    data_csv: Path | None = None,
    panel_w: int = 720,
) -> Path:
    dead = _load_cold_bed(dead_dir)
    dense = _load_cold_bed(dense_dir)
    extent = _extent_from_csv(data_csv)
    if extent is None:
        xmin = ymin = 0.0
        xmax = float(dead.shape[1])
        ymax = float(dead.shape[0])
    else:
        xmin, xmax, ymin, ymax = extent

    aspect = (ymax - ymin) / (xmax - xmin) if xmax != xmin else 1.0
    panel_h = max(200, int(panel_w * aspect))

    # origin='lower' equivalent for PIL (row 0 at bottom of map → flip for image top = north)
    dead_img = Image.fromarray(np.flipud(_shade_rgb(dead, vmin=vmin, vmax=vmax))).resize(
        (panel_w, panel_h), Image.BILINEAR
    )
    dense_img = Image.fromarray(np.flipud(_shade_rgb(dense, vmin=vmin, vmax=vmax))).resize(
        (panel_w, panel_h), Image.BILINEAR
    )
    cbar = Image.fromarray(_colorbar_strip(panel_h, vmin=vmin, vmax=vmax))

    # Poster-scale type (readable from ~1–2 m on a printed board).
    font_t = _load_font(52, bold=True)
    font_s = _load_font(34)
    font_cbar = _load_font(30)

    pad, gap = 40, 32
    title_h, label_h, cbar_label_w = 96, 120, 130
    panel_block = panel_w + 12 + 40 + cbar_label_w
    canvas = Image.new(
        "RGB",
        (pad * 2 + panel_block * 2 + gap, pad * 2 + title_h + panel_h + label_h),
        (255, 255, 255),
    )
    draw = ImageDraw.Draw(canvas)
    draw.text(
        (pad, 22),
        "PT cold-label topography — equal resource, Stancomb (final round)",
        fill=(0, 0, 0),
        font=font_t,
    )

    y0 = title_h + pad // 2
    panels = (
        (pad, dead_img, "Sparse ladder T=[1, 1.35]  cold bed"),
        (pad + panel_block + gap, dense_img, "Dense ladder T=[1, 1.05]  cold bed"),
    )
    for x, img, title in panels:
        canvas.paste(img, (x, y0))
        cbar_big = cbar.resize((40, panel_h), Image.NEAREST)
        canvas.paste(cbar_big, (x + panel_w + 12, y0))
        tx = x + panel_w + 60
        draw.text((tx, y0), f"{vmax:.0f}", fill=(0, 0, 0), font=font_cbar)
        draw.text((tx, y0 + panel_h - 36), f"{vmin:.0f}", fill=(0, 0, 0), font=font_cbar)
        draw.text(
            (tx, y0 + panel_h // 2 - 60),
            "Bed\nElevation\n[m]",
            fill=(0, 0, 0),
            font=font_cbar,
        )
        draw.text(
            (x, y0 + panel_h + 14),
            f"{title}\nx [{xmin:.0f}, {xmax:.0f}] m   y [{ymin:.0f}, {ymax:.0f}] m",
            fill=(0, 0, 0),
            font=font_s,
        )

    outfile.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(outfile)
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
    parser.add_argument(
        "--data-csv",
        type=Path,
        default=REPO_ROOT / "MCMC_implementation" / "data" / "StancombWillsDataGridded.csv",
    )
    args = parser.parse_args(argv)
    csv = args.data_csv if args.data_csv.is_file() else None
    out = plot_pair(
        dead_dir=args.dead_dir,
        dense_dir=args.dense_dir,
        outfile=args.outfile,
        data_csv=csv,
    )
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
