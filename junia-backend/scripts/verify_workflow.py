"""End-to-end check against the scientific API inside its container."""
import io
import json
import time
import urllib.request
from pathlib import Path

import numpy as np
import xarray as xr

BASE = "http://127.0.0.1:8000"

def request(path, body=None):
    payload = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=660) as response:
        raw = response.read()
        return json.loads(raw) if "json" in response.headers.get("Content-Type", "") else raw

for attempt in range(60):
    try:
        request("/health")
        break
    except OSError:
        time.sleep(1)
else:
    raise RuntimeError("API did not start")

assert b"Research workbench" in request("/platform/")
assert b"initialize()" in request("/platform/assets/app.js")
assert request("/capabilities")["scientific_execution"]
print("PASS: web interface, assets, and scientific capabilities", flush=True)

report = {}
full = request("/prepare", {"dataset_id": "stancomb-wills-prepared", "region_id": "stancomb-wills"})
# Reuse the documented demonstration subset, preserving its original observations.
with xr.open_dataset("/backend/generated/sgs_demo.nc") as demo:
    bounds = [float(demo.x.min()), float(demo.y.min()), float(demo.x.max()), float(demo.y.max())]
small = request("/prepare", {"dataset_id": "stancomb-wills-prepared", "region_id": "stancomb-wills", "bbox": bounds})

for method, preparation, parameters in [
    ("mcmc", full, {"n_iterations": 3, "num_batches": 2}),
    ("sgs", small, {"radius":10000,"num_points":12,"variogram":{"major_range":5000,"minor_range":5000,"azimuth":0,"sill":1,"nugget":0,"vtype":"exponential"}}),
]:
    experiment = request("/experiments", {"preparation_id":preparation["id"],"method":method,"random_seed":20251019,"name":"Automated prototype verification","parameters":parameters})
    run = request(f"/experiments/{experiment['id']}/run", {})
    assert run["provenance"]["runtime_revision"] != "unavailable", "Runtime revision missing"
    assert len(run["provenance"]["prepared_netcdf_sha256"]) == 64
    if run["status"] != "completed":
        raise RuntimeError(f"{method} failed: {run}")
    path = f"/experiments/{experiment['id']}/runs/{run['run_id']}"
    assert request(path)["status"] == "completed"
    assert request(path + "/artifacts/provenance.json")["runtime_revision"] == run["provenance"]["runtime_revision"]
    assert request(f"/experiments/{experiment['id']}/runs")["runs"]
    basis = request(path + "/artifacts/data_basis.json")
    assert len(basis["source_csv_sha256"]) == 64
    assert basis["radar_derived_bed_cells"] > 0
    raw = request(path + "/artifacts/result.nc")
    with xr.open_dataset(io.BytesIO(raw), engine="scipy") as ds:
        ds.load()
        assert np.isfinite(ds.bed.values).all()
        assert "observation_mask" in ds and "observed_bed" in ds
        if method == "sgs":
            observed = ds.observation_mask.values == 1
            np.testing.assert_allclose(ds.bed.values[observed], ds.observed_bed.values[observed], rtol=0, atol=1e-6)
        shape = dict(ds.sizes)
    assert request(path + "/artifacts/bed.png").startswith(b"\x89PNG")
    assert request(path + "/artifacts/bed.pdf").startswith(b"%PDF")
    report[method] = {"experiment_id":experiment["id"],"run_id":run["run_id"],"shape":shape,"summary":run["summary"],"download_verified":True}
    print(f"PASS: {method} execution, status, NetCDF and figures", flush=True)
experiment = request("/experiments", {"preparation_id":full["id"],"method":"pt","random_seed":20251019,"name":"PT API verification","parameters":{"n_iterations":3,"rounds":2,"temperatures":[1,1.01]}})
run = request(f"/experiments/{experiment['id']}/run", {})
assert run["status"] == "completed", run
assert run["summary"]["replicas"] == 2
assert run["summary"]["rounds"] == 2
assert run["summary"]["swap_attempts"] == 2
path = f"/experiments/{experiment['id']}/runs/{run['run_id']}"
assert request(path)["status"] == "completed"
assert request(path + "/artifacts/round_metrics.csv")
report["pt"] = run
print("PASS: PT API launch, two replicas, two exchange attempts and metric downloads", flush=True)
Path("/backend/generated/workflow_verification.json").write_text(json.dumps(report, indent=2))
print("PASS: full prototype workflow; scientific calibration remains provisional")
