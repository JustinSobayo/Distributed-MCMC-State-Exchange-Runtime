# File index

Short guide to the main files and folders in this repository.

## Top level

| Path | Description |
|------|-------------|
| `README.md` | Project overview, figures, setup, and usage |
| `FILE_INDEX.md` | This file-by-file guide |
| `LICENSE` | MIT license for this project |
| `requirements.txt` | Pip dependency pin list |
| `.gitignore` | Files intentionally left out of git |

## Notebooks and science workflow

| Path | Description |
|------|-------------|
| `MCMC_implementation/notebooks/T1_LoadData.ipynb` | Load and grid glacier inputs |
| `MCMC_implementation/notebooks/T2_StatisticalAnalysis.ipynb` | Variogram / SGS initial bed |
| `MCMC_implementation/notebooks/T3_LargeScaleChain.ipynb` | Large-scale CRF MCMC |
| `MCMC_implementation/notebooks/T4_SmallScaleChain.ipynb` | Small-scale SGS MCMC and multiple beds |
| `MCMC_implementation/notebooks/Visualizations.ipynb` | Science figures for the study area |
| `MCMC_implementation/gstatsMCMC/` | Live temperature-aware science package used by the runtime |
| `MCMC_implementation/geostatisticalMCMC/` | Reference upstream science tree and notebooks |

## Distributed PT runtime

| Path | Description |
|------|-------------|
| `MCMC_implementation/scripts/run_two_replica_pt.py` | Launch C++ coordinator + Python workers from YAML |
| `MCMC_implementation/workers/` | Replica workers, YAML validation, TCP protocol helpers |
| `MCMC_implementation/adapters/` | Stancomb / glacier_crf / synthetic adapters |
| `MCMC_implementation/configs/` | Experiment YAMLs for baseline and PT runs |
| `MCMC_implementation/environment.yml` | Conda environment for the science stack |
| `cpp_runtime/` | C++17 TCP coordinator source and tests |
| `slurm/` | HiPerGator batch scripts |
| `docs/` | User guides for glacier profiles, metrics, GPU PT, Apptainer |

## Data and figures

| Path | Description |
|------|-------------|
| `MCMC_implementation/data/StancombWillsDataGridded.csv` | Gridded Stancomb inputs used by the runtime |
| `MCMC_implementation/data/sgs_bed.txt` | Initial SGS bed |
| `MCMC_implementation/data/lsc_bed.txt` | Example large-scale-chain bed |
| `MCMC_implementation/data/small-scale chain data/` | Multiple bed realizations + loss traces |
| `assets/readme/` | README figures, including the Gator Glaciology logo |
| `assets/poster/FINAL_POSTER.pdf` | Final GLY4930 poster PDF |
| `assets/poster/` | Poster PDF plus ladder / swap diagnostic figures |
| `figures/bed_realizations/` | PNG images of multiple bed realizations from this project's bed arrays |
