import hashlib
import json
from pathlib import Path

import numpy as np
import xarray as xr

from gstatsim_custom.interpolate import sgs

source = Path("/input/stancomb_wills.nc")
output = Path("/output")
output.mkdir(parents=True, exist_ok=True)

with xr.open_dataset(source) as dataset:
    data = dataset.load()

# Select a reproducible 20×20 subset with observations and gaps.
selected = None
for row in range(0, data.sizes["y"] - 19, 10):
    for col in range(0, data.sizes["x"] - 19, 10):
        subset = data.isel(y=slice(row, row + 20),
                           x=slice(col, col + 20))
        bed = subset.bed.values
        count = np.isfinite(bed).sum()
        if 30 <= count <= 200 and np.nanstd(bed) > 1:
            selected = subset
            break
    if selected is not None:
        break

if selected is None:
    raise ValueError("No suitable demonstration subset found")

bed = selected.bed.values.copy()
observed = np.isfinite(bed)
xx, yy = np.meshgrid(selected.x.values, selected.y.values)

# Demonstration assumptions, not fitted research parameters.
variogram = {
    "major_range": 5000,
    "minor_range": 5000,
    "azimuth": 0,
    "sill": 1,
    "nugget": 0,
    "vtype": "exponential",
}
settings = dict(
    variogram=variogram,
    radius=10000,
    num_points=12,
    ktype="ok",
    quiet=True,
)

seeds = [42, 43, 44]
runs = []
for seed in seeds:
    result = sgs(xx, yy, bed.copy(), seed=seed, **settings)
    assert np.isfinite(result).all(), "Nonfinite simulation values"
    np.testing.assert_allclose(
        result[observed], bed[observed], rtol=0, atol=1e-6
    )
    runs.append(result)
    print(f"Seed {seed}: observations preserved", flush=True)

repeat = sgs(xx, yy, bed.copy(), seed=42, **settings)
np.testing.assert_array_equal(runs[0], repeat)

ensemble = xr.Dataset(
    {
        "simulated_bed": (("realization", "y", "x"), np.stack(runs)),
        "observed_bed": (("y", "x"), bed),
    },
    coords={
        "realization": seeds,
        "x": selected.x.values,
        "y": selected.y.values,
    },
    attrs={
        "status": "Prototype; uncalibrated variogram",
        "scientific_metadata_status": "provisional",
        "method": "Existing repository SGS with normal-score transformation",
    },
)
for name in ensemble.data_vars:
    ensemble[name].attrs["units"] = "m"

target = output / "sgs_demo.nc"
ensemble.to_netcdf(target, engine="scipy")
with xr.open_dataset(target) as restored:
    xr.testing.assert_equal(ensemble, restored.load())

report = {
    "shape": list(bed.shape),
    "observations": int(observed.sum()),
    "simulated_cells_per_run": int((~observed).sum()),
    "seeds": seeds,
    "variogram": variogram,
    "radius": settings["radius"],
    "num_points": settings["num_points"],
    "ktype": settings["ktype"],
    "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    "observations_preserved": True,
    "repeatability_verified": True,
    "netcdf_reload_verified": True,
    "limitations": "Uncalibrated parameters; provisional scientific metadata; "
                   "subset selected for observation coverage, not representativeness",
}
(output / "sgs_demo.validation.json").write_text(
    json.dumps(report, indent=2), encoding="utf-8"
)
print(json.dumps(report, indent=2))