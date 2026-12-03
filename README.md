<img width="953" height="733" alt="Screenshot 2026-12-03 at 8 48 53 AM" src="https://github.com/user-attachments/assets/5bac4dcc-7a8b-4b1e-b47c-db23e39595bb" />


# Distributed MCMC State-Exchange Runtime

**Stancomb–Wills Glacier • Parallel Tempering • Mass-Conserving Bed Topography**

Repository for my GLY4930 final project: a distributed parallel-tempering (PT) runtime for geostatistical MCMC used to explore uncertainty in Antarctic subglacial bed topography. The scientific sampler builds on [geostatisticalMCMC](https://github.com/NiyaShao/geostatisticalMCMC) (Shao et al., 2025). The Stancomb notebook packaging pattern follows [TopographyMCMC](https://github.com/Bakari-K/TopographyMCMC).

> Goal: keep the glacier science intact, then make it practical to run many tempered replicas on HPC without rewriting the MCMC chain loop.

---

## Table of Contents

1. [Overview](#overview)
2. [Study Area](#study-area)
3. [Methods](#methods)
4. [Poster](#poster)
5. [Quick Start](#quick-start)
6. [Workflow Notebooks](#workflow-notebooks)
7. [Results and Figures](#results-and-figures)
8. [Repository Structure](#repository-structure)
9. [Data Acknowledgements](#data-acknowledgements)
10. [Package Dependencies](#package-dependencies)
11. [References](#references)
12. [License and Contributors](#license-and-contributors)

---

## Overview

Subglacial bed elevation is a major uncertainty in ice-sheet models. Traditional interpolation can produce beds that are too smooth or that violate mass conservation. Geostatistical MCMC improves this by generating beds that are both realistically rough and physically constrained.

This project adds a YAML-driven distributed runtime around that science:

- Science workers run tempered Stancomb `chain_crf` replicas
- A C++ TCP coordinator synchronizes rounds and exchanges temperatures with a Metropolis-coupled swap rule
- Equal-resource baselines compare PT against independent cold chains
- HiPerGator / Slurm scripts make the campaigns reproducible

Why this matters: climate researchers need software that is not only scientifically correct, but also scalable enough to explore uncertainty with multiple realizations.

---

## Study Area

The case study is **Stancomb–Wills Glacier** in East Antarctica. Fast-flowing ice, sparse radar constraints, and mass-conservation requirements make this a strong test problem for MCMC bed inference.

<p align="center">
  <img src="assets/readme/StancombWillsGlacierLocation.png" alt="Stancomb-Wills Glacier location" width="720"/>
</p>

<p align="center"><em>Figure: Stancomb–Wills study-area context (shared Stancomb packaging figure).</em></p>

<p align="center">
  <img src="assets/readme/IceVelocityMagnitude.png" alt="Ice velocity magnitude" width="720"/>
</p>

<p align="center"><em>Figure: ice-velocity magnitude, one of the key MCMC inputs (shared Stancomb packaging figure).</em></p>

---

## Methods

### Glacier MCMC workflow

1. **T1** load and grid velocity, elevation-change, SMB, and bed conditioning data
2. **T2** fit a variogram and create an initial SGS bed
3. **T3** run the large-scale CRF chain to reduce mass-flux residual
4. **T4** run the small-scale chain and save multiple beds for uncertainty

<p align="center">
  <img src="assets/readme/MCMCDiagram.png" alt="MCMC method diagram" width="720"/>
</p>

<p align="center"><em>Figure: high-level MCMC workflow diagram used for method context.</em></p>

### Distributed parallel tempering layer

Parallel tempering runs replicas at different temperatures. Hotter replicas accept uphill moves more easily; exchanges can return that exploration to the cold chain (`T = 1`).

Local moves use tempered Metropolis acceptance. Neighbor temperature exchanges use the Metropolis-coupled MCMC swap probability

\[
P = \min\big(1,\ \exp[(1/T_A - 1/T_B)(E_A - E_B)]\big)
\]

following the Metropolis-coupled / parallel-tempering literature (Atchadé et al., 2011; also Kone & Kofke, 2005; Vousden et al., 2016). Neighbor swap-acceptance targets for ladder design are typically about 20–40%.

Laloy et al. (2016) is an important methods reference for this project: it shows how parallel tempering can improve posterior exploration for high-dimensional geostatistical inverse problems, which motivated matching equal-resource cold vs PT campaigns here.

This repository’s contribution is the infrastructure around that idea:

```text
YAML config
  -> Python launcher
  -> C++ coordinator (TCP)
  -> N Python science workers
  -> summary.json + round_metrics.json + optional beds
```

Workers keep the large bed arrays locally. The coordinator exchanges **temperature labels**, not full topography arrays.

<p align="center">
  <img src="assets/poster/pt_ladder_compare_dead_vs_dense.png" alt="Dead vs dense PT ladder comparison" width="820"/>
</p>

<p align="center"><em>Figure: sparse ladders freeze swaps; denser ladders restore temperature exchange (project PT result).</em></p>

---

## Poster

The GLY4930 final poster PDF lives here:

- [`assets/poster/FINAL_POSTER.pdf`](assets/poster/FINAL_POSTER.pdf)

Supporting poster figures (ladder diagnostics, cold-bed comparison, architecture panels) are in [`assets/poster/`](assets/poster/).

Poster takeaway: denser temperature spacing and longer campaigns restore neighbor swap acceptance and cold-label mobility, but healthier exchange does not automatically produce a different final cold bed on the short runs shown. Mixing health and topography improvement are separate questions.

---

## Quick Start

### Clone

```bash
git clone https://github.com/JustinSobayo/Distributed-MCMC-State-Exchange-Runtime.git
cd Distributed-MCMC-State-Exchange-Runtime
```

### Create the environment

```bash
conda env create -f MCMC_implementation/environment.yml
conda activate gstatsMCMC
export PYTHONPATH="$PWD/MCMC_implementation"
```

Optional pip path:

```bash
python -m pip install -r requirements.txt
```

### Build the C++ coordinator

```bash
cmake -S cpp_runtime -B cpp_runtime/build -DCMAKE_BUILD_TYPE=Release
cmake --build cpp_runtime/build -j
```

### Synthetic smoke test

```bash
python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/two_replica_pt_synthetic.yaml
```

### Stancomb PT example

```bash
python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/four_replica_stancomb_pt.yaml
```

Matched no-exchange control:

```bash
python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/four_replica_stancomb_baseline_cold.yaml
```

More detailed guides live in [`docs/`](docs/README.md).

---

## Workflow Notebooks

| Notebook | What it does |
|----------|--------------|
| `MCMC_implementation/notebooks/T1_LoadData.ipynb` | Load and preprocess glacier datasets |
| `MCMC_implementation/notebooks/T2_StatisticalAnalysis.ipynb` | Variogram + initial SGS bed |
| `MCMC_implementation/notebooks/T3_LargeScaleChain.ipynb` | Large-scale mass-conserving MCMC |
| `MCMC_implementation/notebooks/T4_SmallScaleChain.ipynb` | Small-scale chain and multiple realizations |
| `MCMC_implementation/notebooks/Visualizations.ipynb` | Study-area and workflow visualizations |

These notebooks complete the glacier workflow. The YAML + C++/Python runtime then scales tempered replicas for distributed experiments.

---

## Results and Figures

### Multiple bed realizations (this project)

Uncertainty needs more than one map. The images below are rendered from the small-scale-chain bed arrays stored in this repository under

`MCMC_implementation/data/small-scale chain data/Stancomb_sgs1_bed_*.txt`

These are **not** reused result panels from TopographyMCMC.

<p align="center">
  <img src="figures/bed_realizations/stancomb_bed_realizations_montage.png" alt="Multiple Stancomb bed realizations from this project" width="900"/>
</p>

<p align="center"><em>Figure: multiple Stancomb bed realizations from this project's small-scale-chain outputs.</em></p>

Individual realization images are in [`figures/bed_realizations/`](figures/bed_realizations/).

### Distributed PT diagnostics (this project)

- Dense ladders restore swap acceptance and cold-label movement
- Current-temperature-rank scheduling keeps exchanges adjacent after temperatures move between workers
- Short matched HiPerGator runs recovered healthy swap rates and completed temperature round trips; wall-clock difference versus independent cold chains was small, so scientific speedup remains an open question for longer campaigns

<p align="center">
  <img src="assets/poster/pt_cold_beds_dead_vs_dense.png" alt="PT cold beds dead vs dense" width="820"/>
</p>

<p align="center"><em>Figure: final cold beds from sparse vs dense ladder runs remain nearly identical on short campaigns, even after swap health recovers.</em></p>

<p align="center">
  <img src="assets/poster/pt_swap_health_r600.png" alt="Swap acceptance by PT configuration" width="820"/>
</p>

<p align="center"><em>Figure: closer temperatures and more rounds restore neighbor swap acceptance.</em></p>

---

## Repository Structure

```text
Distributed-MCMC-State-Exchange-Runtime/
├── README.md
├── FILE_INDEX.md
├── LICENSE
├── requirements.txt
├── assets/
│   ├── readme/                 # README figures + Gator Glaciology logo
│   └── poster/                 # FINAL_POSTER.pdf + poster figures
├── figures/
│   └── bed_realizations/       # bed realization PNGs from this project's data
├── docs/                       # user guides
├── cpp_runtime/                # C++ TCP coordinator
├── slurm/                      # HiPerGator scripts
└── MCMC_implementation/
    ├── environment.yml
    ├── notebooks/              # T1–T4 + visualizations
    ├── configs/                # YAML experiments
    ├── adapters/               # science adapters
    ├── workers/                # replica workers + protocol
    ├── scripts/                # launchers and analysis
    ├── gstatsMCMC/             # live tempered science code
    ├── geostatisticalMCMC/     # reference upstream science
    └── data/                   # gridded Stancomb inputs + beds
```

For a file-by-file description, see [`FILE_INDEX.md`](FILE_INDEX.md).

---

## Data Acknowledgements

This project depends on publicly available Antarctic datasets and published methods:

- MEaSUREs InSAR-Based Antarctica Ice Velocity Map (NSIDC-0484)
- Surface mass balance from RACMO
- MEaSUREs ITS_LIVE elevation change (NSIDC-0782)
- BedMachine Antarctica (NSIDC-0756)
- Bedmap radar / topography products
- MEaSUREs MODIS Mosaic of Antarctica grounding-line related products (NSIDC-0730)

Study-area input figures used for context above follow the Stancomb packaging shared with [TopographyMCMC](https://github.com/Bakari-K/TopographyMCMC). Bed-realization and PT diagnostic figures in the Results section are from this project's own outputs.

---

## Package Dependencies

Primary environment file:

- `MCMC_implementation/environment.yml`

Pinned pip list:

- `requirements.txt`

Core packages include `numpy`, `scipy`, `pandas`, `matplotlib`, `numba`, `scikit-gstat`, `gstools`, `gstatsim`, `xarray`, `pyproj`, `jupyterlab`, and `PyYAML`.

Build tools for the coordinator:

- CMake 3.20+
- C++17 compiler

---

## References

- Shao, N., MacKie, E., Field, M., & McCormack, F. (2025). A Markov chain Monte Carlo approach for geostatistically simulating mass-conserving subglacial topography. https://doi.org/10.31223/x5sb2r
- Kone, A., & Kofke, D. A. (2005). Selection of temperature intervals for parallel-tempering simulations. *Journal of Chemical Physics*. https://doi.org/10.1063/1.1917749
- Atchadé, Y. F., Roberts, G. O., & Rosenthal, J. S. (2011). Towards optimal scaling of metropolis-coupled MCMC. *Journal of Computational and Graphical Statistics*.
- Vousden, W. D., Farr, W. M., & Mandel, I. (2016). Dynamic temperature selection for parallel tempering. *Monthly Notices of the Royal Astronomical Society*. https://arxiv.org/abs/1501.05823
- Laloy, E., Linde, N., Vrugt, J. A., & Jacques, D. (2016). Merging parallel tempering with sequential geostatistical resampling for improved posterior exploration of high-dimensional subsurface categorical fields. *Advances in Water Resources*.
- Syed, S., Bouchard-Côté, A., Deligiannidis, G., & Doucet, A. (2022). Non-reversible parallel tempering. https://arxiv.org/abs/1905.02939
- Upstream science code: [geostatisticalMCMC](https://github.com/NiyaShao/geostatisticalMCMC)
- Stancomb packaging reference: [TopographyMCMC](https://github.com/Bakari-K/TopographyMCMC)

---

## License and Contributors

- License: [MIT](LICENSE)
- Author: **Justin Sobayo**
- Scientific method and `gstatsMCMC` lineage: Shao et al. / [geostatisticalMCMC](https://github.com/NiyaShao/geostatisticalMCMC)
- Contributor: **Bakari K.** — Stancomb notebook packaging and study-area workflow figures via [TopographyMCMC](https://github.com/Bakari-K/TopographyMCMC)

<p align="center">
  <img src="assets/readme/logo.png" alt="Gator Glaciology logo" width="120"/>
</p>

<p align="center"><em>Gator Glaciology lab</em></p>
