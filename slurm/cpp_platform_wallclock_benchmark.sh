#!/bin/bash
#SBATCH --job-name=cpp_wallclock
#SBATCH --account=gly4930
#SBATCH --qos=gly4930
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=12:00:00
#SBATCH --output=/blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs/%x-%j.out
#SBATCH --error=/blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs/%x-%j.err
#
# C++ TCP coordinator platform wall-clock benchmark (6× Stancomb r400 pair).
# Submit from repo root:
#   mkdir -p /blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs
#   sbatch slurm/cpp_platform_wallclock_benchmark.sh

set -euo pipefail

REPO_ROOT="${SLURM_SUBMIT_DIR:-/blue/gly4930/justinsobayo/mcmc_runtime/Distributed-MCMC-State-Exchange-Runtime}"
cd "${REPO_ROOT}"

mkdir -p /blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs
mkdir -p "${REPO_ROOT}/results/campaign_logs"

if [[ -z "${PY:-}" ]]; then
  if [[ -x /blue/gly4930/justinsobayo/mcmc_runtime/envs/gstatsMCMC/bin/python ]]; then
    export PY=/blue/gly4930/justinsobayo/mcmc_runtime/envs/gstatsMCMC/bin/python
  else
    export PY=python
  fi
fi
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export CPP_BINARY="${CPP_BINARY:-${REPO_ROOT}/cpp_runtime/build/pt_coordinator}"

echo "SLURM_JOB_ID=${SLURM_JOB_ID:-none} host=$(hostname) PY=${PY}"
"${PY}" -c "import sys,numpy,yaml; print(sys.executable); print('numpy', numpy.__version__)"

chmod +x MCMC_implementation/scripts/run_cpp_platform_wallclock_benchmark.sh
exec MCMC_implementation/scripts/run_cpp_platform_wallclock_benchmark.sh
