# Distributed MCMC State-Exchange Runtime

Distributed parallel-tempering (PT) runtime for glacier bed / topography MCMC
(Stancomb Wills via `gstatsMCMC`).

- **UI:** YAML configs + CLI (no GUI)
- **Network:** coordinator **listens**; workers **dial out** over TCP (length-prefixed JSON)
- **Author:** Justin Sobayo

C++ control-plane work is tracked separately — see
[`docs/cpp_state_communication_implementation_plan.md`](docs/cpp_state_communication_implementation_plan.md).

---

## Fast local setup (clone → smoke)

```bash
git clone https://github.com/JustinSobayo/Distributed-MCMC-State-Exchange-Runtime.git
cd Distributed-MCMC-State-Exchange-Runtime
```

### Linux / macOS

```bash
bash scripts/setup_local.sh
```

### Windows (PowerShell)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_local.ps1
```

These scripts create the `gstatsMCMC` conda env (from
`MCMC_implementation/environment.yml`) when conda is available, otherwise pip-install
from `requirements.txt`, then run a **tiny synthetic 2-replica PT smoke** (5 rounds).

### Manual local setup

```bash
conda env create -f MCMC_implementation/environment.yml
conda activate gstatsMCMC

# required so `workers` / `adapters` import
export PYTHONPATH="$PWD/MCMC_implementation"          # bash
# Windows PowerShell:
#   $env:PYTHONPATH = "$PWD\MCMC_implementation"

python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/two_replica_pt_synthetic.yaml
```

---

## How to use (local)

1. Pick or edit a YAML under `MCMC_implementation/configs/`.
2. From the **repo root**, with `PYTHONPATH` set and the env active:

```bash
# synthetic / laptop-friendly
python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/two_replica_baseline_cold.yaml

python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/two_replica_pt_synthetic.yaml
```

Stancomb configs need data under `MCMC_implementation/data` (or paths set in YAML).
Prefer **synthetic** on a laptop; use Stancomb on HiPerGator.

### Useful YAML knobs

| Field | Controls |
|-------|----------|
| `sampling.replicas` | Number of worker processes |
| `sampling.temperatures` | Temperature ladder |
| `sampling.rounds` / `batch_n_iterations` | Compute budget |
| `exchange.enabled` / `pairing` | Temperature exchange on/off; `neighbor_odd_even` |
| `runtime.coordinator_host` / `coordinator_port` | Listen address (`port: 0` = ephemeral) |
| `runtime.output_dir` | Results directory (`results/` is gitignored) |

---

## How to use (HPC / HiPerGator + Slurm)

Do **not** run long Stancomb campaigns on a login node.

### Interactive compute session

```bash
srun --account=gly4930 --qos=gly4930 -c 10 --mem=48gb -t 48:00:00 --pty bash -i

cd /blue/gly4930/<user>/mcmc_runtime/Distributed-MCMC-State-Exchange-Runtime
module load conda    # if needed
conda activate /blue/gly4930/<user>/mcmc_runtime/envs/gstatsMCMC
export PY="$(which python)"
export PYTHONPATH="$PWD/MCMC_implementation"

# literature ladder pilot (6×/8× r400) — good first run
STAGE=pilot bash MCMC_implementation/scripts/run_stancomb_literature_campaign.sh
```

### Batch submit (survives laptop disconnect)

From the **repo root on the login node** (after `git pull`):

```bash
mkdir -p /blue/gly4930/<user>/mcmc_runtime/campaign_logs

sbatch --export=ALL,STAGE=pilot,PY=/blue/gly4930/<user>/mcmc_runtime/envs/gstatsMCMC/bin/python \
  slurm/stancomb_literature_campaign.sh
```

`STAGE` options: `pilot` | `production` | `six_prod` | `all`  
Slurm script: `slurm/stancomb_literature_campaign.sh` (10 CPUs, 48G, 48h by default).

Check progress:

```bash
squeue -u $USER
tail -f /blue/gly4930/<user>/mcmc_runtime/campaign_logs/stancomb_lit_pt-*.out
```

### Plot results (laptop or compute)

```bash
python MCMC_implementation/scripts/plot_four_replica_stancomb.py \
  --baseline-dir benchmarks/<baseline_run> \
  --pt-dir benchmarks/<pt_run> \
  --output-dir figures/<stem> \
  --stem <stem> \
  --burnin-round 80    # use ~80 for r400 pilots; ~400 for r2000
```

---

## Poster figures

Compilation plan (what to paste where):  
[`docs/poster_visualization_compilation_plan.md`](docs/poster_visualization_compilation_plan.md)

Staged assets for the poster:

```text
assets/poster/
  StancombWillsGlacierLocation.png   # study area (Bakari)
  Topographies.png                   # BedMachine / chain baselines (Bakari)
  MCMCDiagram.png                    # MCMC cartoon (Bakari)
  pt_dead_ladder_T1.35.png           # low a_swap (~0.008)
  pt_dense_ladder_T1.05.png          # higher a_swap (~0.165)
  pt_swap_health_r600.png            # 2-rep swap health (~0.51)
```

**Keep for center-bottom PT comparison:** `pt_dead_ladder_T1.35.png` + `pt_dense_ladder_T1.05.png`.

---

## Layout

```text
MCMC_implementation/   adapters, workers, configs, science copy, Bakari figures
cpp_runtime/           C++ coordinator scaffold (see implementation plan)
scripts/setup_local.*  one-shot local setup
slurm/                 HiPerGator job scripts
docs/                  plans + poster handoffs
assets/poster/         figures staged for the poster
figures/               generated run diagnostics (often gitignored)
benchmarks/            archived run metrics (often gitignored)
```
