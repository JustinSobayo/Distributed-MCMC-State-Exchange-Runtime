# Antarctic Bed Topography Research Platform

**Junia Celestin | University of Florida | Stancomb-Wills Glacier**

This is the `junia-development` branch of the shared Distributed MCMC State-Exchange Runtime repository. Junia's contribution is the researcher-facing platform in [`junia-backend/`](junia-backend/): a web interface, data preparation, experiment configuration, execution adapters, downloadable results, provenance records, and SGS validation workflows.

The platform connects Antarctic data to Sequential Gaussian Simulation (SGS) and **existing scientific MCMC implementations**. Justin's runtime and the upstream scientific code are dependencies, not claimed as Junia's original algorithms. See [contribution boundaries](junia-backend/CONTRIBUTIONS.md).

## Project overview and purpose

The shape of the ground beneath a glacier influences how the ice moves, but radar surveys only measure parts of that hidden landscape. This project focuses on **Stancomb-Wills Glacier, Antarctica**, and provides a repeatable way to prepare observations, run existing simulation tools, and inspect possible bed surfaces.

The purpose of the platform is to reduce repeated manual work and keep the inputs, settings and outputs of an experiment together. Through a local web interface, a researcher can prepare the repository data, configure an experiment, launch it in Docker, and retrieve results with records of how they were produced. Separately prepared NASA radar inputs support the SGS research examples shown below.

The project demonstrates both **a usable research workflow** and **initial testing of radar-based SGS predictions**. Its simulations represent possible bed surfaces; they are not a complete or fully validated map of the ground beneath the glacier.

## System workflow

```mermaid
flowchart TD
    A["Researcher uses the web interface"] --> B["FastAPI: prepare repository data"]
    B --> C["Check coordinates, grid and missing values"]
    C --> D["Save prepared NetCDF and source records"]
    N["Separately prepared NASA radar cell means"] --> D
    D --> E["Save method, parameters and random seed"]
    E --> F{"Execute in local Docker"}
    F --> G["SGS: simulate between radar-supported cells"]
    F --> H["Existing single-chain MCMC implementation"]
    F --> I["Existing replica-exchange / PT implementation"]
    G --> J["Bed grid, figures and run records"]
    H --> J
    I --> K["Exchange metrics and run records"]
    J --> L["View status and download results in the interface"]
    K --> L
    L --> M["Review settings, logs and source/software provenance"]
```

**SGS and MCMC are separate execution options, not mandatory consecutive steps.** The integrated MCMC/PT paths require the full repository grid and existing initialization; the NASA-only small-grid preparations are used for SGS. The platform invokes scientific tools from a separate runtime checkout mounted read-only. Data checks establish input consistency; predictive accuracy requires separate tests, such as the radar-track holdout evaluation below. Cluster deployment remains planned.

## Simulation results

### NASA radar-conditioned SGS

![Three NASA radar-conditioned SGS realizations at 250 m spacing](junia-backend/figures/poster_sgs_250m.png)

Three possible bed surfaces on a **49 x 49 grid at 250 m spacing**, covering a roughly 12 km subregion. Circles mark **94 radar-supported cell averages**; the remaining **2,307 cells** are simulated. The maps use seeds 301, 302, and 303 and share an elevation scale. Colors are interpolated for display; the underlying simulation remains a 250 m grid. A [native-cell rendering](junia-backend/figures/poster_sgs_250m_native_cells.png) shows the actual grid cells.

These realizations use NASA 2018 IceBridge radar records distributed through the [Bedmap collection on Source Cooperative](https://source.coop/englacial/bedmap). Finer spacing does not establish increased predictive accuracy. [Grid settings and run identifiers](junia-backend/evidence/nasa_resolution_comparison.json).

### Existing single-chain MCMC executed through the platform

![Single-chain MCMC bed output for Stancomb-Wills](junia-backend/figures/poster_mcmc_approved.png)

Output from Justin's existing single-chain Python MCMC baseline on the full **500 x 500 source grid at 500 m spacing**. The displayed run attempted four proposals and accepted three. This figure demonstrates the platform's ability to execute the existing implementation and retrieve numerical and graphical outputs. It does **not** establish convergence or reconstruction accuracy, and much of a short run's field reflects its initialization. Elevation references remain partly provisional.

### Separate radar-track holdout evaluation (500 m grid)

Three complete NASA radar trajectory IDs were excluded from conditioning, with a 1 km guard around withheld-track cells. The evaluation compared ensemble-mean predictions against **283 withheld cell averages**, using three seeds per setting.

| Method | RMSE (m) | MAE (m) |
|---|---:|---:|
| SGS, 5 km correlation range | 109.15 | 81.59 |
| SGS, 20 km correlation range | 89.94 | 67.18 |
| Inverse-distance baseline | 93.83 | 69.94 |

The 20 km setting reduced RMSE by **17.6% relative to the 5 km setting** in these selected test areas. This is a within-campaign test of 500 m radar cell means, **not an accuracy assessment of the 250 m figures or the entire glacier**. The setting was selected in earlier compiled-data experiments that may share survey provenance. Three realizations do not establish calibrated uncertainty. [Full recorded protocol and results](junia-backend/evidence/nasa_radar_track_validation_report.json).

## What the platform does

1. Prepares and checks the repository's 250,000-cell Stancomb-Wills grid.
2. Saves experiment settings and random seeds.
3. Runs SGS, existing single-chain Python MCMC, or local replica-exchange/PT workflows.
4. Displays execution history, figures, and run settings in a browser.
5. Exports NetCDF, figures, metrics, logs, and source/software provenance.

SGS and single-chain MCMC export bed maps and NetCDF. The integrated PT launcher exports exchange metrics; final per-replica bed export is not provided by this integration.

## Run locally

Requirements: Docker Desktop and a separate compatible checkout of Justin's runtime. The historical scientific files in this branch are not a replacement for the reviewed runtime checkout.

From `junia-backend/`, build images in order:

```powershell
docker build -t junia-backend .
docker build -f Dockerfile.sgs -t junia-sgs .
docker build -f Dockerfile.mcmc -t junia-mcmc .
powershell -ExecutionPolicy Bypass -File .\scripts\start_platform.ps1 -RuntimeDir "C:\path\to\justin-runtime-review"
```

Keep the terminal open. Visit **http://127.0.0.1:8003/platform/**. API documentation: http://127.0.0.1:8003/docs.

The startup script mounts the shared prepared CSV input from this repository and the separate scientific runtime read-only. A fresh checkout does not include prior saved executions: use the figures and evidence linked above to inspect the recorded research results. [Detailed setup, API, validation, and limitations](junia-backend/README.md).

## Technology

HTML, CSS and JavaScript interface; Python/FastAPI backend; NumPy, pandas and xarray for data processing; Matplotlib figures; NetCDF outputs; Docker environments; Git/GitHub version control.

## Scope and remaining work

Demonstrated locally: data preparation, web interface, SGS execution, single-chain MCMC execution, two-replica PT exchanges, artifact retrieval, provenance, and limited SGS holdout evaluation.

Pending: broader independent accuracy tests, scientific calibration, complete source metadata confirmation (including SMB conventions), sufficient MCMC/PT convergence diagnostics, and a verified SLURM deployment. The included SLURM file is a handoff template. Authentication, durable background scheduling, and multi-user operation are outside this local prototype. No C++ runtime execution, cluster performance improvement, or glacier-wide accuracy is claimed.

## Contributions and shared repository structure

| Location | Role |
|---|---|
| `junia-backend/` | Junia's platform, tests, integration code, documentation and research figures |
| `MCMC_implementation/` | Inherited scientific implementation, adapters, notebooks and shared inputs |
| `cpp_runtime/`, `containers/`, `scripts/`, `slurm/`, `docs/` | Inherited shared runtime project/scaffold; not presented as Junia's platform implementation |

Keeping inherited files on a branch does not change their authorship. They are retained to preserve dependencies and avoid introducing upstream deletions during a later merge. [Exact branch baseline and attribution notes](junia-backend/CONTRIBUTIONS.md).

The repository's existing [GPL-3.0 license](LICENSE) and upstream attribution are retained.
