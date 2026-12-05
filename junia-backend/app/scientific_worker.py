"""Container-only scientific entry point. Runtime checkout remains read-only."""
import argparse
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.data_basis import describe_data_basis, annotate_output


def save_output(ds, folder):
    ds.attrs["scientific_metadata_status"] = "provisional"
    ds.attrs["interpretation"] = "Prototype output; convergence and predictive accuracy not established"
    target = folder / "result.nc"
    ds.to_netcdf(target, engine="scipy")
    with xr.open_dataset(target, engine="scipy") as restored:
        xr.testing.assert_equal(ds, restored.load())
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 6), constrained_layout=True)
    im = ax.pcolormesh(ds.x / 1000, ds.y / 1000, ds.bed, shading="nearest", cmap="viridis")
    ax.set(xlabel="Source-grid x (km)", ylabel="Source-grid y (km)", title="Prototype simulated bed elevation")
    ax.set_aspect("equal")
    if ds.attrs.get("method") == "sgs" and "observation_mask" in ds:
        xx, yy = np.meshgrid(ds.x.values / 1000, ds.y.values / 1000)
        observed = ds.observation_mask.values == 1
        ax.scatter(xx[observed], yy[observed], s=14, facecolors="none", edgecolors="black", linewidths=0.6, label="Radar-derived input cells")
        ax.legend(loc="lower left", fontsize=7, framealpha=0.9)
    fig.colorbar(im, ax=ax, label="Elevation (m; reference unverified)")
    fig.savefig(folder / "bed.png", dpi=300)
    fig.savefig(folder / "bed.pdf")
    plt.close(fig)


def mcmc(config, folder, runtime, prepared_file):
    sys.path.insert(0, str(runtime / "MCMC_implementation"))
    import adapters.topography_mcmc_adapter as module
    from benchmarks.single_chain_baseline import run_baseline
    instances = []
    class CapturingAdapter(module.TopographyMCMCAdapter):
        def __init__(self):
            super().__init__()
            instances.append(self)
    # Scope the instrumentation to this subprocess; no scientific source edits.
    with patch.object(module, "TopographyMCMCAdapter", CapturingAdapter):
        summary = run_baseline(config)
    bed = instances[-1].checkpoint()["current_bed"]
    import yaml
    settings = yaml.safe_load(config.read_text())
    frame = pd.read_csv(Path(settings["science"]["data_dir"]) / "StancombWillsDataGridded.csv")
    if not np.isfinite(bed).all():
        raise ValueError("MCMC produced nonfinite bed values")
    ds = xr.Dataset({"bed": (("y", "x"), bed)}, coords={"x": np.sort(frame.x.unique()), "y": np.sort(frame.y.unique())})
    ds.bed.attrs["units"] = "m"
    ds.attrs["method"] = "single_chain_python_mcmc"
    with xr.open_dataset(prepared_file) as source:
        annotate_output(ds, source.load(), "mcmc")
    save_output(ds, folder)
    return summary


def sgs(request, folder, runtime):
    sys.path.insert(0, str(runtime / "MCMC_implementation/gstatsMCMC"))
    from gstatsim_custom.interpolate import sgs as simulate
    with xr.open_dataset(request["prepared_file"]) as source:
        ds = source.load()
    bed = ds.bed.values.copy()
    observed = np.isfinite(bed)
    if bed.size > 2500:
        raise ValueError("SGS prototype supports at most 2500 cells; create a smaller preparation")
    if observed.sum() < 10 or np.std(bed[observed]) == 0:
        raise ValueError("SGS requires at least 10 nonconstant conditioning observations")
    p = request["parameters"]
    xx, yy = np.meshgrid(ds.x.values, ds.y.values)
    def run():
        return simulate(xx, yy, bed.copy(), variogram={k:v for k,v in p["variogram"].items() if v is not None}, radius=p["radius"], num_points=p["num_points"], seed=request["random_seed"], quiet=True)
    result = run()
    if not np.isfinite(result).all():
        raise ValueError("SGS returned nonfinite values")
    np.testing.assert_allclose(result[observed], bed[observed], rtol=0, atol=1e-6)
    np.testing.assert_array_equal(result, run())
    output = xr.Dataset({"bed": (("y", "x"), result), "observed_bed": (("y", "x"), bed)}, coords={"x": ds.x, "y": ds.y})
    output.bed.attrs["units"] = "m"
    output.observed_bed.attrs["units"] = "m"
    output.attrs.update(method="sgs", random_seed=request["random_seed"])
    annotate_output(output, ds, "sgs")
    save_output(output, folder)
    return {"conditioning_cells": int(observed.sum()), "simulated_cells": int((~observed).sum()), "repeatability_verified": True, "observations_preserved": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", type=Path, required=True)
    args = parser.parse_args()
    request = json.loads(args.request.read_text())
    folder = args.request.parent
    runtime = Path(os.environ.get("MCMC_RUNTIME_DIR", "/runtime"))
    if request["method"] == "mcmc":
        summary = mcmc(folder / "runtime.yaml", folder, runtime, request["prepared_file"])
    elif request["method"] == "pt":
        import subprocess
        subprocess.run([sys.executable, "-u", str(runtime / "MCMC_implementation/scripts/run_two_replica_pt.py"), "--config", str(folder / "runtime.yaml")], cwd=runtime, check=True)
        summary = json.loads((folder / "summary.json").read_text())
        # Existing PT launcher exports metrics, not per-replica final beds.
        summary["bed_export_available"] = False
    else:
        summary = sgs(request, folder, runtime)
    with xr.open_dataset(request["prepared_file"]) as source:
        summary["data_basis"] = describe_data_basis(source.load(), request["method"])
    (folder / "data_basis.json").write_text(json.dumps(summary["data_basis"], indent=2, allow_nan=False), encoding="utf-8")
    import importlib.metadata
    summary["software_versions"] = {name: importlib.metadata.version(name) for name in ["numpy", "scipy", "xarray", "scikit-learn", "scikit-gstat"]}
    (folder / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False))
