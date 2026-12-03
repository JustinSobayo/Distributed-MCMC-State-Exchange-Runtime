# Distributed MCMC State-Exchange Runtime

Repository containing a **distributed parallel-tempering (PT) runtime** for mass-conserving subglacial topography MCMC. The scientific sampler is the bundled `gstatsMCMC` package derived from [**geostatisticalMCMC**](https://github.com/NiyaShao/geostatisticalMCMC). The Stancomb–Wills Glacier workflow and notebooks follow the same T1–T4 pattern as [**TopographyMCMC**](https://github.com/Bakari-K/TopographyMCMC). This repository adds a YAML-driven C++ coordinator + Python replica workers, equal-resource baselines, and optional Apptainer packaging so researchers can enable temperature exchange **without rewriting** the geostatisticalMCMC chain loop.

## Table of Contents

- [Overview](#overview)
- [Purpose and Audience](#purpose-and-audience)
- [How the Application Works](#how-the-application-works)
- [Background](#background)
- [Methodology](#methodology)
- [Usage Guide](#usage-guide)
- [Understanding Outputs](#understanding-outputs)
- [Repository Structure](#repository-structure)
- [Results](#results)
- [Current Limitations](#current-limitations)
- [Data](#data)
- [References](#references)
- [Contributors](#contributors)

---

## Overview

Subglacial bed inference with geostatisticalMCMC is expensive and multimodal. Parallel tempering can improve mixing when the temperature ladder is healthy, but only under **equal-resource** controls and with a runtime that can run many replicas safely.

This project provides:

- A **YAML interface** for PT knobs (ladder, rounds, exchange on/off, bed dumps, output paths)
- A **`glacier_crf` science profile** so any glacier that follows the TopographyMCMC / T3 large-scale data contract can point `science.data_dir` at its folder
- Bundled science under `MCMC_implementation/gstatsMCMC` with a small Metropolis **temperature** hook required for PT (`T=1` preserves the original cold accept rule)
- Coordinator **listens** / workers **dial out** over length-prefixed JSON (HiPerGator-friendly)

---

## Purpose and Audience

### Why this application exists

Independent MCMC chains can spend a long time in one region of a difficult
posterior. Parallel tempering runs replicas at several temperatures: the cold
replica samples the target distribution, while hotter replicas accept uphill
moves more readily and can potentially cross energy barriers. Exchanges can
then return that exploration to the cold chain.

This repository separates that coordination from the glacier science code. A
researcher describes an experiment in YAML; the runtime starts isolated chain
workers, synchronizes proposal batches, proposes temperature exchanges, and
writes reproducible diagnostics. Beds remain in worker memory or on shared
storage rather than being sent through the coordinator.

This is useful for:

- **Glaciology and cryosphere researchers** using mass-conserving MCMC to infer
  subglacial bed topography and quantify uncertainty.
- **geostatisticalMCMC / TopographyMCMC users** who want to test PT without
  rewriting the `chain_crf` sampling loop.
- **HPC users** who need repeatable CPU or GPU replica campaigns launched
  through Slurm.
- **MCMC researchers and students** comparing PT against an equal-compute set
  of independent cold chains.
- **Distributed-systems developers** studying a C++ TCP coordinator with
  process-isolated Python scientific workers.

You do not need glacier data to try the runtime: the synthetic configuration
exercises the complete coordinator/worker protocol. Running a real study
requires gridded glacier inputs and a scientifically reviewed profile.

This is not a universal drop-in wrapper for arbitrary MCMC code. New samplers
need an adapter that implements the worker contract, and PT is only expected to
help targets with meaningful barriers or modes. It does not automatically make
every MCMC workload faster.

---

## How the Application Works

```text
PT YAML
  -> Python launcher and configuration validation
  -> C++17 TCP coordinator
  -> N isolated Python replica workers
  -> bundled gstatsMCMC chain_crf on CPU or CUDA
  -> summary, per-round metrics, and optional bed snapshots
```

1. The launcher validates the YAML, chooses an available coordinator port, and
   starts the C++ coordinator plus one worker process per replica.
2. Each worker builds its own scientific chain and owns its RNG, temperature,
   energy, and current bed.
3. During each round, every worker attempts
   `sampling.batch_n_iterations - 1` local proposals.
4. The coordinator waits at a barrier, records energies and timings, and, when
   exchange is enabled, sorts workers by their current temperature and performs
   odd/even Metropolis exchanges between adjacent temperature ranks.
5. Accepted exchanges change worker temperatures; full bed arrays remain local.
6. Results are written beneath `runtime.output_dir`.

The bundled launcher runs coordinator and workers as separate processes on one
host—normally one Slurm compute node. The TCP protocol supports outbound worker
connections, but this repository does not yet include a production multi-node
worker launcher. Do not expose the unauthenticated protocol to an untrusted
network.

---

## Background

The primary case study is the **Stancomb–Wills Glacier** (Eastern Antarctica), matching TopographyMCMC. The large-scale chain (`chain_crf`) randomly perturbs topography under a mass-conservation loss; the small-scale chain (`chain_sgs`) is part of the geostatisticalMCMC / TopographyMCMC notebook pipeline but is **not** the PT adapter path yet.

The MCMC method is described in:

Shao, N., MacKie, E., Field, M., & McCormack, F. (2025). *A Markov chain Monte Carlo approach for geostatistically simulating mass-conserving subglacial topography.* https://doi.org/10.31223/x5sb2r

Upstream science repository: https://github.com/NiyaShao/geostatisticalMCMC  

Notebook-oriented Stancomb packaging: https://github.com/Bakari-K/TopographyMCMC

Neighbor swap-acceptance targets for PT ladder design are typically ~20–40% (Kone & Kofke; Atchadé; Vousden, Farr & Mandel). See [References](#references).

---

## Methodology

1. **Science setup (notebooks / geostatisticalMCMC)** — Load and grid inputs (T1), SGS init bed (T2), configure large-scale CRF (T3). Record variogram, `sigma_mc`, and RandField settings.
2. **Export artifacts** — Gridded CSV + init bed (+ `science_profile.yaml`) into a data directory.
3. **PT YAML** — Choose `science.problem`, point at `data_dir` / profile, set temperatures and `exchange.enabled`.
4. **Launch** — `run_two_replica_pt.py` starts one coordinator and N worker processes. Each worker owns a local chain; the coordinator only exchanges **temperatures** (beds stay local).
5. **Diagnostics** — `a_swap`, per-edge rates, cold-label mobility, energy traces; optional final `beds/cold_bed.npy`.

**Important:** The live import path is `MCMC_implementation/gstatsMCMC` (tempered `run(..., temperature=1.0)`). Do not replace it with an unmodified upstream copy that lacks the `temperature` argument — the adapter will fail at startup. At `T=1`, acceptance matches the classic untempered Metropolis rule.

---

## Usage Guide

### Choose the path that matches your goal

- **Verify installation:** use `two_replica_pt_synthetic.yaml`; no glacier data
  or GPU is required.
- **Reproduce the included case study:** use a `stancomb` configuration with
  `StancombWillsDataGridded.csv` and `sgs_bed.txt`.
- **Run your own glacier:** copy `science_profile_template.yaml` and
  `glacier_crf_pt_template.yaml`, then point both files at your exported T3
  artifacts.
- **Establish a fair control:** copy the PT YAML, set every temperature to
  `1.0`, and set `exchange.enabled: false`.
- **Use GPUs:** set `science.backend: cuda` and allocate exactly one visible GPU
  per replica.
- **Run a campaign on Slurm:** start from a script under `slurm/`, replacing the
  account, QOS, paths, and resources for your cluster.

### Prerequisites

- Python environment from `MCMC_implementation/environment.yml`
- CMake 3.20+ and a C++17 compiler
- Linux for production/HPC runs; macOS is suitable for development and small
  local checks
- Shared input/output storage visible to every process
- For CUDA: a compatible PyTorch installation and one GPU per replica

### Environment

```bash
git clone https://github.com/JustinSobayo/Distributed-MCMC-State-Exchange-Runtime.git
cd Distributed-MCMC-State-Exchange-Runtime

conda env create -f MCMC_implementation/environment.yml
conda activate gstatsMCMC
export PYTHONPATH="$PWD/MCMC_implementation"
```

Build the required C++ control plane before running the setup helper's
synthetic smoke or launching a configuration:

```bash
cmake -S cpp_runtime -B cpp_runtime/build -DCMAKE_BUILD_TYPE=Release
cmake --build cpp_runtime/build -j
ctest --test-dir cpp_runtime/build --output-on-failure
```

Fast smoke (Linux/macOS / Windows):

```bash
bash scripts/setup_local.sh
# PowerShell: scripts\setup_local.ps1
```

The setup helper prepares or reuses the Python science environment, then runs
the synthetic integration smoke against the built coordinator.

### Quick synthetic smoke (no glacier data)

```bash
python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/two_replica_pt_synthetic.yaml
```

### Stancomb (frozen T3 builder)

Requires `StancombWillsDataGridded.csv` and `sgs_bed.txt` under `science.data_dir` (same contract as TopographyMCMC `data/`).

```bash
python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/four_replica_stancomb_pt.yaml
```

Matched no-PT baseline: use a config with `exchange.enabled: false` and all temperatures `1.0` (see `four_replica_stancomb_baseline_cold.yaml`).

### Any glacier / your own geostatisticalMCMC experiment (`glacier_crf`)

This is the path for researchers who already use TopographyMCMC-style notebooks or geostatisticalMCMC to set up **their** study area.

1. In notebooks (T1→T2→T3 style), produce:
   - a **gridded CSV** (one row per cell; columns listed below)
   - an **initial bed** text array matching the grid
   - notebook values for variogram, `sigma_mc`, RandField / region settings
2. Put CSV + bed in a folder, e.g. `MCMC_implementation/data/my_glacier/`.
3. Copy and edit the science profile:

```bash
cp MCMC_implementation/configs/profiles/science_profile_template.yaml \
   MCMC_implementation/data/my_glacier/science_profile.yaml
```

4. Copy and edit the PT run YAML:

```bash
cp MCMC_implementation/configs/glacier_crf_pt_template.yaml \
   MCMC_implementation/configs/my_glacier_pt.yaml
```

Set at least:

```yaml
science:
  problem: glacier_crf
  data_dir: MCMC_implementation/data/my_glacier
  config: MCMC_implementation/data/my_glacier/science_profile.yaml
sampling:
  temperatures: [1.0, 1.01, 1.025, 1.05]   # exactly one 1.0 when exchange is on
exchange:
  enabled: true                            # false + all T=1 → matched multi-cold
logging:
  save_beds: true
runtime:
  output_dir: results/my_glacier_pt
```

Every knob is commented in the templates. Full schema notes: [`docs/glacier_science_profile.md`](docs/glacier_science_profile.md).

5. Launch:

```bash
python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/my_glacier_pt.yaml
```

**CSV columns required** (same spirit as TopographyMCMC `StancombWillsDataGridded.csv`):  
`x`, `y`, `bed`, `dhdt`, `smb`, `velx`, `vely`, `bedmap_mask`, `bedmap_surf`, `bedmap_bed`, `highvel_mask`, `bedmachine_thickness`.  
Cell spacing must match `grid.resolution` in the science profile.

Example Stancomb profile for comparing `glacier_crf` vs the frozen `stancomb` builder:  
`MCMC_implementation/configs/profiles/stancomb_t3.yaml`.

### Useful YAML knobs (PT run file)

| Field | Meaning |
|-------|---------|
| `science.problem` | `synthetic` \| `stancomb` \| `glacier_crf` |
| `science.data_dir` | Folder with gridded CSV + init bed |
| `science.config` | Science profile path (**required** for `glacier_crf`; must be `null` for `stancomb`/`synthetic`) |
| `sampling.replicas` / `temperatures` | Ladder (length must match; one `1.0` if PT on) |
| `sampling.rounds` / `batch_n_iterations` | Budget (`run(n)` → `n-1` proposals per round) |
| `exchange.enabled` | PT on/off |
| `logging.save_beds` | Write `output_dir/beds/cold_bed.npy` at end |
| `runtime.output_dir` | Results directory |

### Apptainer (optional)

Build once on a compute node, then run YAML-only:

```bash
module load apptainer
bash scripts/apptainer_build.sh
bash scripts/apptainer_run_pt.sh MCMC_implementation/configs/glacier_crf_pt_template.yaml
```

Details: [`docs/apptainer.md`](docs/apptainer.md).

### HiPerGator

Do **not** run long Stancomb jobs on a login node.

```bash
srun --account=gly4930 --qos=gly4930 -c 10 --mem=48gb -t 48:00:00 --pty bash -i
cd /blue/gly4930/<user>/mcmc_runtime/Distributed-MCMC-State-Exchange-Runtime
conda activate /blue/gly4930/<user>/mcmc_runtime/envs/gstatsMCMC
export PYTHONPATH="$PWD/MCMC_implementation"

python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/four_replica_stancomb_pt.yaml
```

Literature ladder campaign: `slurm/stancomb_literature_campaign.sh` / `STAGE=pilot`.

To verify current-temperature-rank pairing with a short six-replica run:

```bash
sbatch slurm/cpp_ranked_neighbor_smoke.sh
```

The smoke performs 300,000 total proposals in a few minutes of active sampling
and fails unless every recorded proposal joins adjacent
temperature ranks, including after labels move to non-neighboring worker IDs.

For unattended work, prefer `sbatch`. Edit the account, QOS, log path, CPU,
memory, and time directives before submission:

```bash
mkdir -p /blue/<account>/<user>/mcmc_runtime/campaign_logs
sbatch slurm/cpp_long_wallclock_benchmark.sh
squeue -u "$USER"
```

Once Slurm accepts a job, it runs on the compute node without an open SSH
session or Wi-Fi connection. Disconnecting or stopping `tail -F` does not stop
the job; `scancel <job-id>` does.

For CPU runs, request at least one core per science worker plus capacity for the
launcher/coordinator when wall-clock performance matters. Oversubscribing cores
is acceptable for functional or proposal-based experiments, but it can bias
barrier timing and should be disclosed. For CUDA runs, one GPU per replica is
required.

### Plotting

```bash
python MCMC_implementation/scripts/plot_four_replica_stancomb.py \
  --baseline-dir results/<baseline> --pt-dir results/<pt> \
  --output-dir figures/<stem> --stem <stem> --burnin-round 400
```

### C++ coordinator

Build once on Linux / HiPerGator, then launch configs normally. The C++ TCP
coordinator is the only supported control plane; Python workers own the
scientific CPU/CUDA chains.

```bash
cmake -S cpp_runtime -B cpp_runtime/build -DCMAKE_BUILD_TYPE=Release
cmake --build cpp_runtime/build -j

python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/two_replica_pt_synthetic.yaml
```

Set `science.backend: cuda` for GPU PT; allocate one visible GPU per replica.
See [`docs/gpu_pt.md`](docs/gpu_pt.md). Descent/diversity campaign YAMLs use
`logging.save_beds_every_rounds` (C++ `--save-beds-every-rounds`).

---

## Understanding Outputs

Every successful run writes beneath its configured `runtime.output_dir`:

- `resolved_launch_config.yaml` — the exact normalized configuration launched.
- `summary.json` — experiment identity, replica count, exchange status, final
  temperatures, overall/per-edge swap statistics, and final bed manifest.
- `round_metrics.json` — per-round energies, temperatures, local acceptance,
  swap decisions, cold worker, compute timings, and coordinator wall time.
- `beds/` — final replica beds and the final cold bed when saving is enabled.
- `beds/snapshots/` — periodic cold-bed snapshots for PT or all-replica
  snapshots for the no-exchange baseline.

The included analysis tools answer different questions:

```bash
# Systems cost: matched elapsed coordinator time
python MCMC_implementation/scripts/report_platform_wallclock.py \
  --baseline-dir results/<cold-control> \
  --pt-dir results/<pt-run>

# Scientific descent and movement diagnostics
python MCMC_implementation/scripts/analyze_descent_diversity.py \
  --baseline-dir results/<cold-control> \
  --pt-dir results/<pt-run> \
  --thresholds 150000,130000,120000,111000,105000,100000 \
  --outfile figures/<experiment>.png
```

Interpret the metrics separately:

- **Wall time / proposals per second** measure runtime cost, not sampling
  quality.
- **Time-to-energy threshold** is an optimization/descent proxy. Compare PT
  cold against both the best and mean independent cold chains.
- **Cold-label hops** show local movement near the cold end but do not prove
  full ladder mixing.
- **Temperature round trips** (cold→hot→cold or hot→cold→hot) are stronger
  evidence that states traverse the ladder.
- **`a_swap_by_edge`** diagnoses adjacent temperature-rank edges. Very low rates
  identify ladder bottlenecks; a practical initial target is roughly 0.20–0.40.
- **Bed snapshots, mode coverage, ESS, and autocorrelation** are needed before
  claiming improved posterior exploration.

For a defensible PT comparison, the PT and no-exchange configurations must use
the same backend, replicas, seeds, proposal settings, rounds, data, and compute
allocation. Change only the ladder and exchange setting. Run both arms in the
same Slurm allocation when reporting wall time.

---

## Repository Structure

```text
Distributed-MCMC-State-Exchange-Runtime/
├── README.md
├── requirements.txt
├── MCMC_implementation/
│   ├── environment.yml
│   ├── adapters/              # Topography adapter, glacier_crf, science_profile, Stancomb builder
│   ├── workers/               # replica_worker, pt_config, protocol
│   ├── configs/               # PT YAMLs + profiles/ (science_profile_template, stancomb_t3)
│   ├── scripts/               # launcher, plotters, campaigns
│   ├── gstatsMCMC/            # Live tempered science package (derived from geostatisticalMCMC)
│   ├── geostatisticalMCMC/    # Reference upstream tree (not the live import)
│   ├── notebooks/             # T1–T4 style notebooks (TopographyMCMC lineage)
│   ├── data/                  # Gridded CSV, sgs beds, chain products
│   └── figures/               # Bakari-style science figures when present
├── containers/                # Apptainer definition (mcmc_pt.def)
├── cpp_runtime/               # C++ PT coordinator
├── scripts/                   # setup_local, apptainer_build / apptainer_run_pt
├── slurm/                     # HiPerGator job scripts
├── docs/                      # User guides and metric definitions
├── assets/poster/             # Project presentation figures
├── figures/                   # Generated PT diagnostics
├── benchmarks/                # Archived run metrics
└── results/                   # Run outputs + beds/ (gitignored)
```

---

## Results

Generated campaign diagnostics are written under `figures/`.

Current-temperature-rank scheduler validation on Stancomb:

- A six-replica, 2,000-round smoke checked 5,000 exchange proposals; every
  proposal used adjacent current temperature ranks.
- 3,374 proposals joined temperatures held by non-neighboring worker IDs,
  directly exercising the ranked scheduler.
- Overall swap acceptance was `0.2418`; the cold label moved 224 times and
  reached five of six workers.

Short matched platform benchmark (six CPU workers, 400 rounds, 240,000
proposals per workflow):

- Independent-cold control: `94.065 s`; PT: `92.703 s` (nominally 1.45%
  faster). This difference is too small and the run too short to establish a
  stable platform speedup.
- PT swap acceptance was `0.297`, with 66 cold-label hops, five of six workers
  visited, and two complete temperature round trips.
- PT tied the best cold chain at the `150,000` energy threshold and reached it
  7.3% sooner in proposals than the baseline mean. Deeper thresholds were not
  reached, so the scientific result remains **inconclusive**.

---

## Current Limitations

- The PT adapter covers the large-scale `chain_crf` path; the small-scale
  `chain_sgs` notebook stage is not integrated into PT.
- The launcher is process-distributed on one host. Production multi-node
  orchestration is not included.
- Temperature ladders are fixed; online adaptive ladder tuning is not
  implemented.
- Periodic beds are diagnostics, not restartable coordinator checkpoints.
- The TCP protocol has no authentication or encryption and is intended for
  localhost or a trusted private compute network.
- GPU support requires one device per replica and must be compared only against
  a matched GPU baseline.
- PT is not guaranteed to reduce minimum energy or wall time. It should be
  evaluated with round trips, mode coverage, ESS/autocorrelation, and
  scientifically meaningful bed diversity.

---

## Data

Study-area products follow TopographyMCMC / geostatisticalMCMC conventions. Typical sources for Antarctic high-velocity zones:

- MEaSUREs InSAR-Based Antarctica Ice Velocity Map (NSIDC-0484)
- Surface mass balance (e.g. RACMO)
- MEaSUREs ITS_LIVE elevation change (NSIDC-0782)
- BedMachine (NSIDC-0756)
- Bedmap radar / topography
- MODIS Mosaic of Antarctica grounding-line related products (NSIDC-0730)

Gridded CSV and SGS init beds are **inputs** you place under `science.data_dir`; they are not always shipped in git.

---

## References

**Science**

- Shao, N., MacKie, E., Field, M., & McCormack, F. (2025). A Markov chain Monte Carlo approach for geostatistically simulating mass-conserving subglacial topography. https://doi.org/10.31223/x5sb2r  
- [geostatisticalMCMC](https://github.com/NiyaShao/geostatisticalMCMC)  
- [TopographyMCMC](https://github.com/Bakari-K/TopographyMCMC) (Stancomb notebook packaging)

**Parallel tempering / ladder design**

- Vousden, W. D., Farr, W. M., & Mandel, I. (2016). Dynamic temperature selection for parallel tempering. https://arxiv.org/abs/1501.05823  
- Syed, S., Bouchard-Côté, A., Deligiannidis, G., & Doucet, A. (2022). Non-reversible parallel tempering. https://arxiv.org/abs/1905.02939  
- Neighbor swap-acceptance guidance ~20–40%: Kone & Kofke; Atchadé

**Documentation**

- [`docs/glacier_science_profile.md`](docs/glacier_science_profile.md) — profile path + CSV contract  
- [`docs/apptainer.md`](docs/apptainer.md) — container build/run  
- [`docs/cpp_runtime.md`](docs/cpp_runtime.md) — C++ coordinator
- [`docs/gpu_pt.md`](docs/gpu_pt.md) — CUDA execution
- [`docs/benchmark_metrics.md`](docs/benchmark_metrics.md) — metric definitions
- [`docs/single_chain_baseline.md`](docs/single_chain_baseline.md) — baseline usage

---

## Contributors

- Justin Sobayo  
- Scientific method and `gstatsMCMC` lineage: [geostatisticalMCMC](https://github.com/NiyaShao/geostatisticalMCMC) (Shao et al., 2025)  
- Stancomb notebook packaging and figures: [TopographyMCMC](https://github.com/Bakari-K/TopographyMCMC) (Bakari Kerr and collaborators)
