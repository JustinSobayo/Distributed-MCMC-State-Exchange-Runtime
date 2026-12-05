# Junia's Antarctic Research Platform

Python/FastAPI backend and HTML/CSS/JavaScript workbench for preparing Stancomb-Wills data and executing existing SGS, single-chain MCMC and local parallel-tempering (PT) tools.

[Project results and simulation figures](../README.md) | [Contribution boundaries](CONTRIBUTIONS.md)

## Responsibility and attribution

This folder contains Junia's platform and integration work. The scientific algorithms and runtime are inherited dependencies, mounted from a separate checkout and credited to their original contributors. The platform does not claim authorship of Justin's MCMC implementation or the upstream SGS code. Existing shared files elsewhere in the repository are retained for compatibility, not presented as Junia's original work.

## Local setup

Install Docker Desktop and obtain a compatible separate runtime checkout containing `MCMC_implementation/scripts/run_single_chain_baseline.py` and `run_two_replica_pt.py`, its scientific packages and shared data. The historical source tree in this branch may predate those launchers. The reviewed runtime used the existing Stancomb-Wills data and initialization; arbitrary runtime revisions are not guaranteed compatible.

From this folder:

```powershell
docker build -t junia-backend .
docker build -f Dockerfile.sgs -t junia-sgs .
docker build -f Dockerfile.mcmc -t junia-mcmc .
powershell -ExecutionPolicy Bypass -File .\scripts\start_platform.ps1 -RuntimeDir "C:\path\to\justin-runtime-review"
```

Keep the terminal running. Open http://127.0.0.1:8003/platform/ for the workbench, or http://127.0.0.1:8003/docs for the API. Stop with Ctrl+C. `MCMC_RUNTIME_DIR` can also specify the runtime checkout. If neither option is provided, the script expects the review checkout at its historical relative location.

The startup script mounts the external runtime at `/runtime` and this repository's `MCMC_implementation/data` at `/MCMC_implementation/data`, both read-only. `generated/` is mounted writable for persistent runs. It rebuilds the final image; rebuild base images after changing their requirements.

For a non-scientific development server:

```powershell
python -m pip install -r requirements-dev.txt
python -m uvicorn app.main:app --reload
```

The development interface is http://127.0.0.1:8000/platform/. Preparation, configuration and result viewing work without the scientific runtime; actual simulation execution requires scientific dependencies and a compatible runtime. The interface's capabilities check reports availability.

## Workbench flow

1. Select a full grid or a small SGS region and prepare the data.
2. Choose SGS, MCMC, or PT, save parameters and a random seed.
3. Run the selected configuration and inspect execution status/history.
4. View figures and download numerical results, settings, source records and logs.

The default small SGS demonstration uses repository radar-derived bed values. It is distinct from the NASA-only preparations used for the poster and radar-track evaluation. A fresh clone does not contain the previous `generated/` records or NASA-only preparations. The [tracked figures](figures/) and [evidence](evidence/) preserve selected recorded results, not a claim that runs were executed on the reader's machine.

## API

| Endpoint | Purpose |
|---|---|
| `GET /health`, `GET /capabilities` | Service and scientific execution availability |
| `GET /datasets`, `GET /regions` | Supported input and region definitions |
| `POST /prepare` | Prepare a dataset and return a preparation ID |
| `GET /preparations` | List saved preparations |
| `GET /preparations/{id}` | Retrieve preparation status |
| `GET /preparations/{id}/output` | Download prepared NetCDF |
| `POST /experiments`, `GET /experiments` | Save/list experiment configurations |
| `GET /experiments/{id}` | Retrieve a configuration |
| `POST /experiments/{id}/run` | Execute a configuration |
| `GET /experiments/{id}/runs` | List executions |
| `GET /experiments/{id}/runs/{run_id}` | Retrieve execution status |
| `GET /experiments/{id}/runs/{run_id}/artifacts/{filename}` | Download an allowlisted artifact |

Example preparation request:

```json
{"dataset_id":"stancomb-wills-prepared","region_id":"stancomb-wills"}
```

An optional `bbox` uses inclusive cell centers in source-grid meters: xmin, ymin, xmax, ymax. Preparation IDs, experiment IDs and execution IDs are different. A configuration's legacy `execution_supported=false` does not describe a completed run; use capabilities and the execution record.

## Data preparation

```powershell
python -m data_pipeline.preprocessing
python -m data_pipeline.preprocessing --bbox -600250 1350250 -350750 1599750
```

The default input is `../MCMC_implementation/data/StancombWillsDataGridded.csv`. The pipeline checks required columns, numeric values, finite coordinates, uniqueness, rectangular coverage and 500 m spacing. It orders values by actual coordinates, preserves missing values, and reopens the NetCDF to compare values. It records bounds, shape, missing counts and SHA-256. Default outputs are `generated/stancomb_wills.nc` and `generated/stancomb_wills.validation.json`; API preparations have separate UUID folders.

The prepared repository CSV's source notebook derives bed from Bedmap surface minus compiled radar thickness. The export does not silently reproject, correct vertical references, interpolate gaps or replace missing observations with zero. Some scientific metadata remains provisional. NASA-only preparations record their own source and use radar cell means instead of substituting compiled bed values.

## Execution methods and artifacts

### SGS

SGS execution supports up to 2,500 grid cells with at least ten nonconstant conditioning values. Parameters specify positive `radius`, `num_points`, and a variogram with `major_range`, `minor_range`, `azimuth`, `sill`, `nugget` and `vtype`. Matern additionally requires `s`. The existing package applies a normal-score transformation. The worker preserves conditioning values, repeats the seed to check determinism, and exports one realization per run. Use multiple seeds for an ensemble; example defaults are not automatic calibration.

The poster's NASA-only 250 m subregion has 94 observed cell means and 2,307 simulated cells. Three seeds produce the displayed ensemble. [Settings, bounds and run IDs](evidence/nasa_resolution_comparison.json). [Native-cell figure](figures/poster_sgs_250m_native_cells.png). Display interpolation does not change the numerical grid or prove increased accuracy.

### Single-chain MCMC

The platform invokes Justin's existing Python CPU baseline. Full-grid preparation must match the runtime CSV's hash, coordinates and variable values; cropped or modified inputs are rejected. Initialization uses `sgs_bed.txt`, recorded by checksum. `n_iterations - 1` proposals are made per batch. The worker captures a final checkpoint for NetCDF export without changing scientific source files or acceptance logic. A short successful run demonstrates integration, not convergence or accurate reconstruction.

### Local PT / replica exchange

`method: "pt"` invokes the existing `run_two_replica_pt.py` launcher, with separate worker processes and exchange enabled. For example:

```json
{"n_iterations":3,"rounds":2,"temperatures":[1.0,1.01]}
```

Temperature ladders start at 1 and strictly increase, with 2 to 8 replicas. Full-grid matching is required. The demonstrated smoke run used two replicas and two exchange attempts. Downloads include exchange metrics and resolved launch configuration. This integration does not export final per-replica bed maps and does not demonstrate C++ or SLURM execution.

### Run downloads

Depending on method, runs contain `result.nc`, `bed.png`, `bed.pdf`, `summary.json`, `request.json`, `execution.json`, `runtime.log`, `provenance.json`, `data_basis.json`, single-chain `batch_metrics.csv`/`fingerprint.json`, or PT `round_metrics.csv`/`round_metrics.json`/`resolved_launch_config.yaml`.

NetCDF stores the numerical bed grid. JSON stores labeled configuration, result and source information. Provenance records include runtime revision, actual scientific source hashes, input/initialization hashes, requests and package versions. Source hashes describe actual files; a clean Git checkout is not independently asserted. Output masks describe observations and finite input availability, not predictive confidence. Run settings and provenance are shown in the interface.

## SGS evaluation and recorded results

Run evaluation with the scientific API already running. These commands perform real experiments and can take time.

```powershell
python -m data_pipeline.validate_sgs --base http://127.0.0.1:8003
python -m data_pipeline.validate_sgs_transfer
python -m data_pipeline.validate_radar_tracks --radar-csv "C:\path\to\nasa_2018_stancomb_radar_points.csv" --base http://127.0.0.1:8003
```

- Initial internal evaluation: three selected windows, spatial block holdouts and a 500 m guard, four correlation ranges and three seeds (36 SGS executions).
- Transfer evaluation: six additional 20 x 20 windows, frozen setting, five seeds, and excluded earlier tuning areas (60 executions). The inverse-distance baseline performed better in the pooled transfer test; improvement is not universal.
- NASA-only evaluation: three whole trajectory IDs excluded globally, a 1 km guard, 500 m radar cell means, fixed 5 km/20 km ranges and three seeds (18 executions). No compiled bed field or MCMC initialization enters these SGS inputs.

In the NASA test, 283 held-out cell averages had pooled RMSE 109.15 m for the 5 km setting, 89.94 m for the 20 km setting, and 93.83 m for IDW. The 17.6% reduction is relative to the 5 km setting. This is grouped holdout within one campaign and selected areas, not validation against a new campaign or a result about MCMC. The 250 m poster figures are separate executions and have not had an equivalent accuracy test. [Full NASA report](evidence/nasa_radar_track_validation_report.json).

The NASA point CSV is an external extracted input, not bundled here. Its expected fields include trajectory IDs, projected x/y, bed, thickness and surface; the recorded report identifies the source URL and CSV checksum. NASA data were retrieved from the [Source Cooperative Bedmap collection](https://source.coop/englacial/bedmap). Simulation and holdout protocols do not constitute a general-purpose cloud ingestion service.

Reports and per-run records are written under `generated/validation/`. The NASA validation runner enriches new runs' source attribution after execution, retaining short-named backups and `source_note.json`; numerical results are unchanged. Three/five-draw min-max coverage is exploratory and is not a calibrated confidence interval.

## Checks

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
powershell -ExecutionPolicy Bypass -File .\scripts\verify_workflow.ps1 -RuntimeDir "C:\path\to\justin-runtime-review"
```

Unit tests check API/configuration behavior, interface assets, preprocessing, provenance, masks, validation helpers, missing artifacts, nonzero exits and timeout handling. The Docker workflow check creates new executions and verifies SGS, single-chain MCMC, PT metrics and downloads, writing `generated/workflow_verification.json`. It currently requires existing `generated/sgs_demo.nc` for known subset coordinates; that file supplies coordinates, not reused successful outputs.

## Limitations and next steps

- Scientific source references and units remain partly unresolved. Published RACMO time indices correspond to 2014-2016, but declared SMB units versus annual processing history require scientific review. Original source-file identity is not fully established.
- `python scripts/audit_source_metadata.py` inspects source metadata with optional `requirements-audit.txt`; it does not silently alter scientific inputs.
- Missing height-change values and other finite-input gaps require interpretation. Finite-coverage masks do not repair those gaps.
- Broader independent validation, uncertainty calibration and MCMC/PT mixing/convergence diagnostics remain pending. No glacier-wide accuracy or speedup claim is made.
- `slurm/run_runtime.sbatch` is an unverified handoff template. Actual account, partition, paths and resource settings require an authorized cluster test.
- Execution is synchronous with a timeout. External interruption can leave a stale running record; durable job scheduling/recovery and cancellation are not implemented.
- This is a trusted local Docker prototype. Authentication, multi-user resource scheduling and public hosting are not implemented.

Generated datasets, logs and full execution folders remain ignored by Git. Selected compact figures and evidence are deliberately tracked for review; preserve larger numerical outputs separately. Existing repository GPL-3.0 licensing and upstream credit remain intact.
