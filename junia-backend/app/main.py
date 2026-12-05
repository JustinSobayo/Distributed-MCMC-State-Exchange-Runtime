
from fastapi import FastAPI
from data_pipeline.preprocessing import load_region
from fastapi import HTTPException
from app.schemas import PreparationRequest
from app.services import prepare_dataset
from app.services import get_preparation
from uuid import UUID
from fastapi.responses import FileResponse
from app.services import get_preparation_output
from app.experiment_schemas import ExperimentRequest
from app.experiment_services import create_experiment
from app.experiment_services import get_experiment
from app.mcmc_runner import execute_mcmc
from app.mcmc_runner import get_mcmc_run

app = FastAPI(title="Antarctic Data Preparation Platform")

@app.get("/")
def home():
    return {
        "message": "Junia's Antarctic backend is running!",
        "status": "ready"
    }

@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "antarctic-data-backend",
        "scientific_metadata_status": "provisional",
    }

@app.get("/datasets")
def list_datasets():
    return {
        "datasets": [
            {
                "id": "stancomb-wills-prepared",
                "name": "Stancomb-Wills prepared repository grid",
                "region_id": "stancomb-wills",
                "source_type": "repository_csv",
                "resolution_m": 500,
                "scientific_metadata_status": "provisional",
            }
        ]
    }

@app.get("/regions")
def list_regions():
    return {"regions": [load_region()]}

@app.post("/prepare", status_code=201)
def prepare(request: PreparationRequest):
    try:
        return prepare_dataset(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail="Preparation failed while reading or saving files.",
        ) from exc

@app.get("/preparations/{preparation_id}")
def preparation_status(preparation_id: UUID):
    try:
        return get_preparation(preparation_id)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Preparation not found",
        ) from exc

@app.get("/preparations/{preparation_id}/output")
def download_preparation(preparation_id: UUID):
    try:
        output = get_preparation_output(preparation_id)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Preparation or output not found",
        ) from exc

    return FileResponse(
        path=output,
        media_type="application/x-netcdf",
        filename=f"stancomb-wills-{preparation_id}.nc",
    )

@app.post("/experiments", status_code=201)
def configure_experiment(request: ExperimentRequest):
    try:
        return create_experiment(request)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Preparation not found",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    

@app.get("/experiments/{experiment_id}")
def experiment_details(experiment_id: UUID):
    try:
        return get_experiment(experiment_id)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Experiment not found",
        ) from exc



@app.post("/experiments/{experiment_id}/run")
def run_experiment(experiment_id: UUID):
    try:
        return execute_mcmc(experiment_id)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Required experiment, preparation, or runtime file is missing",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/experiments/{experiment_id}/runs/{run_id}")
def run_details(experiment_id: UUID, run_id: UUID):
    try:
        return get_mcmc_run(experiment_id, run_id)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Run not found",
        ) from exc





from app.mcmc_runner import list_runs, run_artifact

@app.get("/experiments/{experiment_id}/runs")
def experiment_runs(experiment_id: UUID):
    try:
        return {"runs": list_runs(experiment_id)}
    except FileNotFoundError as exc:
        raise HTTPException(404, "Experiment not found") from exc

@app.get("/experiments/{experiment_id}/runs/{run_id}/artifacts/{filename}")
def download_run_artifact(experiment_id: UUID, run_id: UUID, filename: str):
    try:
        path = run_artifact(experiment_id, run_id, filename)
        return FileResponse(path, filename=filename)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Artifact not found") from exc


# Local presentation interface; all simulation actions use the existing API.
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from data_pipeline.preprocessing import BACKEND
import importlib.util
import os
import json

WEB_ROOT = Path(__file__).resolve().parent / "web"
app.mount("/platform/assets", StaticFiles(directory=WEB_ROOT), name="platform-assets")

@app.get("/platform", include_in_schema=False)
@app.get("/platform/", include_in_schema=False)
def platform_interface():
    return FileResponse(WEB_ROOT / "index.html", media_type="text/html")

def saved_records(pattern):
    rows = []
    paths = sorted((BACKEND / "generated").glob(pattern), key=lambda p:p.stat().st_mtime, reverse=True)
    for path in paths[:200]:
        try:
            rows.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return rows

@app.get("/preparations")
def saved_preparations():
    return {"preparations": saved_records("preparations/*/status.json")}

@app.get("/experiments")
def saved_experiments():
    return {"experiments": saved_records("experiments/*/configuration.json")}

@app.get("/capabilities")
def platform_capabilities():
    runtime = Path(os.environ.get("MCMC_RUNTIME_DIR", "/runtime"))
    ready = (runtime / "MCMC_implementation/scripts/run_single_chain_baseline.py").is_file()
    ready = ready and all(importlib.util.find_spec(name) is not None for name in ["yaml", "gstools", "gstatsim"])
    return {"scientific_execution": ready, "methods": ["sgs", "mcmc", "pt"] if ready else [], "scientific_metadata_status":"provisional"}
