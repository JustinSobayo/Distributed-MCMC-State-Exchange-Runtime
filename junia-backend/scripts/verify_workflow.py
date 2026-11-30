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
    if run["status"] != "completed":
        raise RuntimeError(f"{method} failed: {run}")
    path = f"/experiments/{experiment['id']}/runs/{run['run_id']}"
    assert request(path)["status"] == "completed"
    assert request(f"/experiments/{experiment['id']}/runs")["runs"]
    raw = request(path + "/artifacts/result.nc")
    with xr.open_dataset(io.BytesIO(raw), engine="scipy") as ds:
        ds.load()
        assert np.isfinite(ds.bed.values).all()
        shape = dict(ds.sizes)
    assert request(path + "/artifacts/bed.png").startswith(b"\x89PNG")
    assert request(path + "/artifacts/bed.pdf").startswith(b"%PDF")
    report[method] = {"experiment_id":experiment["id"],"run_id":run["run_id"],"shape":shape,"summary":run["summary"],"download_verified":True}
    print(f"PASS: {method} execution, status, NetCDF and figures", flush=True)
Path("/backend/generated/workflow_verification.json").write_text(json.dumps(report, indent=2))
print("PASS: full prototype workflow; scientific calibration remains provisional")
