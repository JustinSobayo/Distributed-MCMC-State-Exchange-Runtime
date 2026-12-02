#!/bin/bash
#SBATCH --job-name=gpu_pt_6x
#SBATCH --account=gly4930
#SBATCH --qos=gly4930
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=128G
#SBATCH --gpus=6
#SBATCH --time=12:00:00
#SBATCH --output=/blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs/%x-%j.out
#SBATCH --error=/blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs/%x-%j.err

set -euo pipefail
ROOT="${SLURM_SUBMIT_DIR:-/blue/gly4930/justinsobayo/mcmc_runtime/Distributed-MCMC-State-Exchange-Runtime}"
cd "$ROOT"
mkdir -p /blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs
export PY="${PY:-/blue/gly4930/justinsobayo/mcmc_runtime/envs/gstatsMCMC/bin/python}"
export STAGE=six
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
exec bash MCMC_implementation/scripts/run_gpu_pt_benchmark.sh
