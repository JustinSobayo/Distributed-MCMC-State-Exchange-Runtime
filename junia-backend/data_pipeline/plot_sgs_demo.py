from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

out = Path("/output")
with xr.open_dataset("/input/sgs_demo.nc") as source:
    ds = source.load()

runs = ds.simulated_bed.values
observed = ds.observed_bed.values
x = ds.x.values / 1000
y = ds.y.values / 1000
xx, yy = np.meshgrid(x, y)
mask = np.isfinite(observed)

# Three realizations with a shared elevation scale.
fig, axes = plt.subplots(
    1, 3, figsize=(12, 4), constrained_layout=True
)
vmin, vmax = float(runs.min()), float(runs.max())

for i, ax in enumerate(axes):
    image = ax.pcolormesh(
        x, y, runs[i], shading="nearest",
        cmap="terrain", vmin=vmin, vmax=vmax,
    )
    ax.scatter(
        xx[mask], yy[mask], s=12,
        facecolors="none", edgecolors="black", linewidths=0.6,
    )
    ax.set_title(f"SGS realization · seed {ds.realization.values[i]}")
    ax.set_xlabel("Source-grid x (km)")
    ax.set_aspect("equal")

axes[0].set_ylabel("Source-grid y (km)")
fig.colorbar(image, ax=axes, label="Bed elevation (m; datum provisional)")
fig.suptitle("Stancomb-Wills subset · circles mark conditioning observations")
fig.savefig(out / "sgs_realizations.png", dpi=300)
fig.savefig(out / "sgs_realizations.pdf")
plt.close(fig)

# A profile through the row with the most observations.
row = int(mask.sum(axis=1).argmax())
fig, ax = plt.subplots(figsize=(8, 4), constrained_layout=True)
for i, seed in enumerate(ds.realization.values):
    ax.plot(x, runs[i, row], label=f"Seed {seed}")

valid = mask[row]
ax.scatter(
    x[valid], observed[row, valid],
    color="black", zorder=5, label="Conditioning observations",
)
ax.set(
    xlabel="Source-grid x (km)",
    ylabel="Bed elevation (m; datum provisional)",
    title=f"SGS profiles · source-grid y = {y[row]:.2f} km",
)
ax.legend()
fig.savefig(out / "sgs_profiles.png", dpi=300)
fig.savefig(out / "sgs_profiles.pdf")
plt.close(fig)

print("Saved realization maps and profiles as PNG and PDF.")