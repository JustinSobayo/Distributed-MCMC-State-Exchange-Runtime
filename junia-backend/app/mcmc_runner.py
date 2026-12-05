from datetime import datetime, timezone
from app.provenance import atomic_json, capture_provenance
from copy import deepcopy
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr
import json
import os
import subprocess
import sys
from uuid import uuid4


def build_runtime_config(experiment, template, data_dir, output_dir):
    if experiment["method"] != "mcmc":
        raise ValueError("This runner supports MCMC only")

    config = deepcopy(template)
    seed = experiment["random_seed"]
    parameters = experiment["parameters"]

    config["experiment"].update(
        name=experiment["name"],
        seed=seed,
        rng_seed=seed,
        rf_seed=(seed + 1) % (2**32),
    )
    config["science"].update(
        problem="stancomb",
        backend="cpu",
        data_dir=str(data_dir),
    )
    config["sampling"].update(
        temperature=1.0,
        batch_n_iterations=parameters["n_iterations"],
        num_batches=parameters["num_batches"],
        budget_mode="proposals",
    )
    config["runtime"]["output_dir"] = str(output_dir)
    return config



def build_pt_config(experiment, template, data_dir, output_dir):
    config = deepcopy(template)
    p = experiment["parameters"]
    seed = experiment["random_seed"]
    config["experiment"].update(name=experiment["name"], seed=seed, rng_seed=seed, rf_seed=seed+1, coordinator_seed=seed)
    config["science"].update(problem="stancomb", backend="cpu", data_dir=str(data_dir))
    config["sampling"].update(replicas=len(p["temperatures"]), temperatures=p["temperatures"], batch_n_iterations=p["n_iterations"], rounds=p["rounds"], warmup_rounds=0)
    config["exchange"].update(enabled=True, pairing="two_replica" if len(p["temperatures"]) == 2 else "neighbor_odd_even")
    config["logging"].update(terminal=True, log_every_rounds=1)
    config["runtime"].update(output_dir=str(output_dir), coordinator_host="127.0.0.1", coordinator_port=0, register_timeout_seconds=300, round_timeout_seconds=300)
    return config


def verify_prepared_input(prepared_file, runtime_dir):
    data_dir = Path(runtime_dir) / "MCMC_implementation" / "data"
    csv_file = data_dir / "StancombWillsDataGridded.csv"
    initial_bed = data_dir / "sgs_bed.txt"

    if not csv_file.is_file() or not initial_bed.is_file():
        raise FileNotFoundError("Runtime CSV or initial SGS bed is missing")

    source_hash = hashlib.sha256(csv_file.read_bytes()).hexdigest()
    frame = pd.read_csv(csv_file)

    with xr.open_dataset(prepared_file) as prepared:
        if prepared.attrs.get("source_sha256") != source_hash:
            raise ValueError("Preparation source differs from runtime CSV")

        if (
            not np.array_equal(prepared.x.values, np.sort(frame.x.unique()))
            or not np.array_equal(prepared.y.values, np.sort(frame.y.unique()))
        ):
            raise ValueError(
                "This runtime requires the full grid; cropped inputs "
                "are not supported yet"
            )

    with xr.open_dataset(prepared_file) as prepared:
        expected = frame.set_index(["y", "x"]).reindex(
            pd.MultiIndex.from_product([prepared.y.values, prepared.x.values], names=["y", "x"])
        )
        for name in expected.columns:
            if name not in prepared:
                raise ValueError(f"Preparation is missing runtime variable {name}")
            actual = prepared[name].values
            original = expected[name].to_numpy(dtype=float).reshape(actual.shape)
            if not np.array_equal(actual, original, equal_nan=True):
                raise ValueError(f"Prepared {name} differs from runtime input")
    return data_dir



def execute_mcmc(experiment_id):
    import yaml

    from app.experiment_services import get_experiment
    from app.services import get_preparation_output
    from data_pipeline.preprocessing import BACKEND

    experiment = get_experiment(experiment_id)

    runtime_dir = Path(os.environ.get("MCMC_RUNTIME_DIR", "/runtime"))
    prepared = get_preparation_output(experiment["preparation_id"])
    data_dir = runtime_dir / "MCMC_implementation/data"
    if experiment["method"] in {"mcmc", "pt"}:
        data_dir = verify_prepared_input(prepared, runtime_dir)

    template_path = (
        runtime_dir / "MCMC_implementation" / "configs"
        / ("two_replica_stancomb_pt.yaml" if experiment["method"] == "pt" else "single_chain_stancomb_crf_baseline.yaml")
    )
    template = yaml.safe_load(template_path.read_text(encoding="utf-8"))

    run_id = str(uuid4())
    folder = BACKEND / "generated" / "experiments" / str(experiment_id) / run_id
    folder.mkdir(parents=True, exist_ok=False)

    config = build_runtime_config(experiment, template, data_dir, folder) if experiment["method"] == "mcmc" else {}
    if experiment["method"] == "pt":
        config = build_pt_config(experiment, template, data_dir, folder)
    config_path = folder / "runtime.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")

    request_path = folder / "request.json"
    request_path.write_text(json.dumps({**experiment, "prepared_file": str(prepared)}, indent=2))
    command = [sys.executable, "-u", str(Path(__file__).with_name("scientific_worker.py")), "--request", str(request_path)]

    provenance = capture_provenance(runtime_dir, prepared, config_path, request_path)
    atomic_json(folder / "provenance.json", provenance)
    result = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "provenance": provenance,
        "run_id": run_id,
        "experiment_id": str(experiment_id),
        "status": "running",
        "runtime_type": "single_chain_python_mcmc" if experiment["method"] == "mcmc" else ("python_parallel_tempering" if experiment["method"] == "pt" else "sgs"),
        "scientific_metadata_status": "provisional",
        "initial_bed_sha256": hashlib.sha256(
            (data_dir / "sgs_bed.txt").read_bytes()
        ).hexdigest(),
    }

    atomic_json(folder / "execution.json", result)
    try:
        with (folder / "runtime.log").open("w", encoding="utf-8") as log:
            with subprocess.Popen(command, cwd=runtime_dir, stdout=log, stderr=subprocess.STDOUT, start_new_session=(os.name != "nt")) as process:
                try:
                    code = process.wait(timeout=600)
                except subprocess.TimeoutExpired:
                    if os.name != "nt":
                        import signal
                        os.killpg(process.pid, signal.SIGKILL)
                    else:
                        process.kill()
                    process.wait()
                    raise
            completed = subprocess.CompletedProcess(command, code)
        result["return_code"] = completed.returncode

        summary_file = folder / "summary.json"
        if completed.returncode != 0 or not summary_file.is_file():
            result["status"] = "failed"
            result["error"] = "Scientific process failed or did not produce summary.json; inspect runtime.log"
        else:
            result["summary"] = json.loads(
                summary_file.read_text(encoding="utf-8")
            )
            result["status"] = "completed"
    except (subprocess.TimeoutExpired, OSError, ValueError) as exc:
        result["status"] = "failed"
        result["error"] = str(exc)

    result["finished_utc"] = datetime.now(timezone.utc).isoformat()
    atomic_json(folder / "execution.json", result)
    return result




def get_mcmc_run(experiment_id, run_id):
    from data_pipeline.preprocessing import BACKEND

    path = (
        BACKEND / "generated" / "experiments"
        / str(experiment_id) / str(run_id) / "execution.json"
    )
    if not path.is_file():
        raise FileNotFoundError("Run not found")

    return json.loads(path.read_text(encoding="utf-8"))





ARTIFACTS = {"data_basis.json", "provenance.json", "result.nc", "bed.png", "bed.pdf", "summary.json", "fingerprint.json", "batch_metrics.csv", "runtime.log", "execution.json", "request.json", "runtime.yaml", "round_metrics.csv", "round_metrics.json", "resolved_launch_config.yaml"}


def run_artifact(experiment_id, run_id, filename):
    from data_pipeline.preprocessing import BACKEND
    if filename not in ARTIFACTS:
        raise FileNotFoundError("Unsupported artifact")
    path = BACKEND / "generated/experiments" / str(experiment_id) / str(run_id) / filename
    if not path.is_file():
        raise FileNotFoundError("Artifact not found")
    return path


def list_runs(experiment_id):
    from data_pipeline.preprocessing import BACKEND
    from app.experiment_services import get_experiment
    get_experiment(experiment_id)
    root = BACKEND / "generated/experiments" / str(experiment_id)
    return [json.loads(p.read_text()) for p in sorted(root.glob("*/execution.json"))]
