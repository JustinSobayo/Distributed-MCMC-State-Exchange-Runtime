"""Bakari-style PT cold beds without matplotlib.pyplot.savefig (crashes on this host)."""
from __future__ import annotations

import os
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"
os.environ["MPLCONFIGDIR"] = str(Path(os.environ.get("TEMP", ".")) / "mplconfig")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LightSource, Normalize
from PIL import Image, ImageDraw, ImageFont

dead = np.load("results/four_replica_stancomb_pt_r2000_T1.35/beds/cold_bed.npy")
dense = np.load("results/four_replica_stancomb_pt_r2000_T1.05/beds/cold_bed.npy")
df = pd.read_csv("MCMC_implementation/data/StancombWillsDataGridded.csv", usecols=["x", "y"])
xmin, xmax = float(df.x.min()), float(df.x.max())
ymin, ymax = float(df.y.min()), float(df.y.max())

vmin, vmax = -2000.0, 2000.0
norm = Normalize(vmin=vmin, vmax=vmax)
cmap = plt.cm.gist_earth
ls = LightSource(azdeg=315, altdeg=45)


def bed_to_rgb(bed: np.ndarray) -> np.ndarray:
    rgba = ls.shade_rgb(cmap(norm(bed)), -bed, blend_mode="overlay")
    return (np.clip(rgba[..., :3], 0, 1) * 255).astype(np.uint8)


def colorbar_strip(height: int, width: int = 36) -> np.ndarray:
    ramp = np.linspace(vmax, vmin, height).reshape(height, 1)
    ramp = np.repeat(ramp, width, axis=1)
    rgba = cmap(norm(ramp))
    return (np.clip(rgba[..., :3], 0, 1) * 255).astype(np.uint8)


panel_w = 520
# preserve aspect from extent
aspect = (ymax - ymin) / (xmax - xmin)
panel_h = int(panel_w * aspect)
dead_rgb = np.flipud(bed_to_rgb(dead))  # display like origin lower after flip for top-left origin PIL
dense_rgb = np.flipud(bed_to_rgb(dense))
# Actually Bakari uses origin=lower with imshow; array[0,0] is SW. PIL puts [0,0] at top-left.
# So flipud once to match geographic north-up as Bakari shows.
dead_img = Image.fromarray(dead_rgb).resize((panel_w, panel_h), Image.BILINEAR)
dense_img = Image.fromarray(dense_rgb).resize((panel_w, panel_h), Image.BILINEAR)
cbar = Image.fromarray(colorbar_strip(panel_h)).resize((28, panel_h), Image.NEAREST)

pad = 24
gap = 18
label_h = 58
title_h = 44
cbar_label_w = 78
panel_block = panel_w + 8 + 28 + cbar_label_w
canvas_w = pad * 2 + panel_block * 2 + gap
canvas_h = pad * 2 + title_h + panel_h + label_h
canvas = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
draw = ImageDraw.Draw(canvas)
try:
    font = ImageFont.truetype("arial.ttf", 16)
    font_s = ImageFont.truetype("arial.ttf", 13)
    font_t = ImageFont.truetype("arial.ttf", 18)
except OSError:
    font = font_s = font_t = ImageFont.load_default()

draw.text(
    (pad, 12),
    "PT cold-label topography — equal resource, Stancomb (final round)",
    fill=(0, 0, 0),
    font=font_t,
)

y0 = title_h + pad // 2
# left panel
x0 = pad
canvas.paste(dead_img, (x0, y0))
canvas.paste(cbar, (x0 + panel_w + 8, y0))
draw.text((x0 + panel_w + 40, y0 + panel_h // 2 - 40), "Bed\nElevation\n[m]", fill=(0, 0, 0), font=font_s)
draw.text((x0 + panel_w + 40, y0), "2000", fill=(0, 0, 0), font=font_s)
draw.text((x0 + panel_w + 40, y0 + panel_h - 16), "-2000", fill=(0, 0, 0), font=font_s)
draw.text(
    (x0, y0 + panel_h + 8),
    "Sparse ladder T∈[1, 1.35]  cold bed\n"
    f"x [{xmin:.0f}, {xmax:.0f}] m   y [{ymin:.0f}, {ymax:.0f}] m",
    fill=(0, 0, 0),
    font=font_s,
)

# right panel
x1 = pad + panel_block + gap
canvas.paste(dense_img, (x1, y0))
canvas.paste(cbar, (x1 + panel_w + 8, y0))
draw.text((x1 + panel_w + 40, y1 := y0 + panel_h // 2 - 40), "Bed\nElevation\n[m]", fill=(0, 0, 0), font=font_s)
draw.text((x1 + panel_w + 40, y0), "2000", fill=(0, 0, 0), font=font_s)
draw.text((x1 + panel_w + 40, y0 + panel_h - 16), "-2000", fill=(0, 0, 0), font=font_s)
draw.text(
    (x1, y0 + panel_h + 8),
    "Dense ladder T∈[1, 1.05]  cold bed\n"
    f"x [{xmin:.0f}, {xmax:.0f}] m   y [{ymin:.0f}, {ymax:.0f}] m",
    fill=(0, 0, 0),
    font=font_s,
)

out = Path("assets/poster/pt_cold_beds_dead_vs_dense.png")
canvas.save(out, dpi=(200, 200))
print("wrote", out, out.stat().st_size)
