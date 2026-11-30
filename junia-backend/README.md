# Antarctic data preparation backend

## Prepare the repository's Stancomb-Wills grid

Run from `junia-backend/` with the Python virtual environment activated:

```powershell
python -m pip install -r requirements.txt
python -m data_pipeline.preprocessing
python -m unittest discover -s tests -v
```

The default input is `../MCMC_implementation/data/StancombWillsDataGridded.csv`.
Outputs are `generated/stancomb_wills.nc` and `generated/stancomb_wills.validation.json`.
Generated data and the temporary Bedmap catalog are ignored by Git.

The pipeline checks required columns, numeric values, finite coordinates, unique
coordinate pairs, complete rectangular coverage, and 500 m spacing. It orders
values by their actual `(y,x)` coordinates, preserves all layers and missing
measurements, and reopens NetCDF to verify every value against the prepared grid.
The report includes source SHA-256, bounds, shape, and missing-value counts.

Optional crop, in the source grid's meter coordinates (inclusive cell centers):

```powershell
python -m data_pipeline.preprocessing --bbox -600250 1350250 -350750 1599750
```

No interpolation, zero filling, vertical correction, or coordinate transformation
is applied. CRS and vertical datum remain explicitly unconfirmed in the export.
Only height/thickness column units are labeled as meters. Other variable units
and mask classes require source confirmation. This is a validated export of the
prepared input, not a claim of scientific calibration or MCMC integration.

Source Cooperative exploratory checks established anonymous S3 access and BAS
survey coverage, but those measurements are not merged into the repository grid.
`source_cooperative.py` remains reserved for a future independent ingestion stage.

## API

```powershell
uvicorn app.main:app --reload
```

The existing root endpoint reports application availability. Data preparation is
run explicitly with the CLI above; it does not run during API startup.

## Docker

Build from this directory: `docker build -t junia-backend .`
Run API: `docker run --rm -p 8000:8000 junia-backend`
To run preparation, mount repository input read-only and generated output writable,
then use `python -m data_pipeline.preprocessing --input /input/StancombWillsDataGridded.csv --output /output/stancomb_wills.nc`.


## Researcher API

Start from junia-backend:

```powershell
python -m uvicorn app.main:app --reload
```

Interactive documentation: http://127.0.0.1:8000/docs

| Endpoint | Purpose |
|---|---|
| GET /health | Check backend availability |
| GET /datasets | List supported datasets |
| GET /regions | Read region configuration |
| POST /prepare | Prepare data and return an ID |
| GET /preparations/{id} | Retrieve saved status |
| GET /preparations/{id}/output | Download NetCDF |

Example preparation request:

```json
{
  "dataset_id": "stancomb-wills-prepared",
  "region_id": "stancomb-wills"
}
```

Preparation runs synchronously. Optional bbox values use source-grid
meters in the order xmin, ymin, xmax, ymax.

Outputs are stored in generated/preparations/{id}/.
Scientific metadata remains provisional.

Install test dependencies and run all tests:

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```



## Experiment configuration

POST /experiments saves a configuration linked to a completed preparation.
GET /experiments/{id} retrieves it using the returned experiment ID.

Required fields:
- preparation_id: existing preparation UUID
- name: experiment name
- method: sgs or mcmc
- random_seed: integer from 0 to 4294967295
- parameters: settings matching the selected method

SGS parameters:
- radius: positive search radius in source-grid meters
- num_points: positive integer neighbor count
- variogram: major_range, minor_range, azimuth, sill, nugget, vtype
- MatÃ©rn variograms additionally require positive smoothness s

MCMC parameters:
- n_iterations: integer >= 2, matching the current Python adapter
- Each adapter batch performs n_iterations - 1 proposals.
- Compatibility with Justin's C++ runtime remains pending.

Configurations have status "configured" and execution_supported=false.
Saving a configuration does not execute a simulation.
Scientific metadata remains provisional.
Example/test parameters are not calibrated research settings.

Records are stored in generated/experiments/{id}/configuration.json.


## Scientific execution and result downloads

Build images in order from this folder:

```powershell
docker build -t junia-backend .
docker build -f Dockerfile.sgs -t junia-sgs .
docker build -f Dockerfile.mcmc -t junia-mcmc .
```

The scientific API requires a read-only runtime checkout at `/runtime`, read-only
preparation CSV inputs at `/MCMC_implementation/data`, and a writable persistent
mount at `/backend/generated`. Use port 8003 for this container.

POST `/experiments/{experiment_id}/run` executes the requested SGS or single-chain
Python MCMC experiment synchronously (600-second limit). GET
`/experiments/{experiment_id}/runs` lists persisted execution records. GET
`/experiments/{experiment_id}/runs/{run_id}` retrieves a record, including failure
status. GET `/experiments/{experiment_id}/runs/{run_id}/artifacts/{filename}`
downloads an allowlisted artifact: `result.nc`, `bed.png`, `bed.pdf`,
`summary.json`, `fingerprint.json`, `batch_metrics.csv`, `runtime.log`,
`execution.json`, `request.json`, or `runtime.yaml`, when present.

Configuration IDs, preparation IDs and execution run IDs are distinct. A
configuration's `execution_supported=false` is a legacy configuration-only field;
check the execution record for the actual run outcome. Runs have separate UUID
folders, explicit seeds, saved requests, logs, and scientific summaries.

### SGS execution

Prepare an explicit smaller bounding box first: SGS API execution is limited to
2500 cells, with at least ten nonconstant conditioning observations. It preserves
observations, repeats the seed to verify determinism, and exports a NetCDF plus
maps. The normal-score transformation is part of the existing SGS package.
The output is one realization per experiment; use distinct seeds for an ensemble.
No variogram fitting or predictive accuracy claim is made.

### MCMC execution

The supported path is Justin's existing **Python single-chain CPU baseline**,
not C++/SLURM or parallel tempering. The prepared file must match the full runtime
CSV's hash, coordinates and variable values; cropped or modified inputs are
rejected. Initialization uses the runtime's `sgs_bed.txt`, recorded by checksum.
The subprocess instruments the adapter class only to capture its final checkpoint;
scientific source files and acceptance logic remain unchanged. The final bed is
exported to NetCDF and reopened for verification, then plotted. This capture code
is in `app/scientific_worker.py`. A short run verifies integration, not convergence.

### Scientific and operational limitations

CRS, vertical datum and some source-unit assumptions remain provisional. SMB
conversion and date indexing require source verification. SLURM execution and
parallel-tempering backend integration remain unimplemented and require a real
cluster/runtime test. No cloud-to-model ingestion automation is claimed.
A process terminated externally can leave a `running` record: inspect logs and
create a new run; automatic recovery/cancellation and a durable job queue are not
implemented. Use on a trusted local workstation; authentication and multi-user
resource scheduling are outside this prototype.


## Parallel Tempering integration

The API now also accepts `method: "pt"` with parameters
`{"n_iterations":3,"rounds":2,"temperatures":[1.0,1.01]}`.
The ladder must start at 1 and strictly increase (2–8 replicas).
The platform translates the experiment into Justin's existing YAML and invokes
`run_two_replica_pt.py` unchanged, using separate worker processes and enabled
temperature exchange. Full-grid input matching is required, as for single-chain
MCMC. Timeout cleanup terminates the runtime process group inside Linux Docker.

Downloads include `round_metrics.csv`, `round_metrics.json`, and
`resolved_launch_config.yaml`. The existing PT launcher exports metrics, not
final per-replica beds; the API marks `bed_export_available=false` for PT.
This integration is local Python PT. No C++ implementation or SLURM submission
is added or claimed. The earlier single-chain-only limitation above is superseded
for local PT execution; cluster validation remains pending.

Run `powershell -ExecutionPolicy Bypass -File .\scripts\verify_workflow.ps1`
from this folder to rebuild and verify SGS, single-chain MCMC, and PT through
HTTP. Existing SGS demo output is required to select the known small test region.


## Final prototype handoff

From `junia-backend`, start the scientific API with:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_platform.ps1
```

If the checkout is elsewhere, pass `-RuntimeDir "C:\path\to\runtime"`.
This starts port 8003; keep the terminal running. Stop with Ctrl+C.
The runtime path can also be set with the MCMC_RUNTIME_DIR environment variable.
A fresh machine must build the base and SGS images first, in the order above.

Verify the full workflow with:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\verify_workflow.ps1
```

Verification creates fresh experiments and a machine-readable report at
`generated/workflow_verification.json`. It does not reuse previous successful
summaries as proof of new execution. The pre-existing small `sgs_demo.nc` provides
only subset coordinates; actual SGS observations are freshly prepared from CSV.

Each run includes downloadable `provenance.json`: exact runtime checkout revision,
actual scientific Python source hashes, prepared NetCDF checksum, runtime CSV and
initial-bed checksums, configuration/request hashes and installed package versions.
Source hashes describe actual files even when a checkout contains local changes;
clean/dirty git status is explicitly not assessed. Execution records contain
start/end timestamps, return code, status, and failure reason where applicable.
Status updates use a same-directory temporary file and replacement to avoid
partial JSON reads. Unit tests cover nonzero exits, timeout termination, missing
summaries, missing artifacts, configuration validation and provenance serialization.

### Demonstration claims

Supported and tested in the recorded workflow: preparation, configuration, SGS,
single-chain MCMC and local Python PT launch; status retrieval and artifact downloads.
SGS and single-chain MCMC export final-bed NetCDF and maps. PT exports coordinator
metrics only. Short smoke runs do not establish mixing, convergence, scientific
accuracy, performance improvement, or calibrated uncertainty. Scientific source
metadata review, cluster SLURM execution, authentication, durable background jobs,
and a user interface remain outside the verified prototype.

Keep generated data out of Git. Preserve the generated verification report and
run folders separately when handing over or presenting the work. No benchmark
speedup claim should be based on four proposals or timings excluding setup.
