#!/bin/bash
#SBATCH --job-name=stancomb_lit_pt
#SBATCH --account=gly4930
#SBATCH --qos=gly4930
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=10
#SBATCH --mem=48G
#SBATCH --time=48:00:00
#SBATCH --output=/blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs/%x-%j.out
#SBATCH --error=/blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs/%x-%j.err
#
# Literature ladder campaign (CPU). One node hosts coordinator + N worker processes.
# Submit from repo root:
#   mkdir -p /blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs
#   sbatch --export=ALL,STAGE=pilot,PY=/path/to/python slurm/stancomb_literature_campaign.sh
#   sbatch --export=ALL,STAGE=production,PY=/path/to/python slurm/stancomb_literature_campaign.sh
#
# STAGE=pilot|production|six_prod|all (default all). Prefer pilot first.

set -euo pipefail

REPO_ROOT="${SLURM_SUBMIT_DIR:-/blue/gly4930/justinsobayo/mcmc_runtime/Distributed-MCMC-State-Exchange-Runtime}"
cd "${REPO_ROOT}"

mkdir -p /blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs
mkdir -p "${REPO_ROOT}/results/campaign_logs"

# Prefer class env if PY unset.
if [[ -z "${PY:-}" ]]; then
  if [[ -x /blue/gly4930/justinsobayo/mcmc_runtime/envs/gstatsMCMC/bin/python ]]; then
    export PY=/blue/gly4930/justinsobayo/mcmc_runtime/envs/gstatsMCMC/bin/python
  else
    export PY=python
  fi
fi
export STAGE="${STAGE:-all}"
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1

echo "SLURM_JOB_ID=${SLURM_JOB_ID:-none} host=$(hostname) STAGE=${STAGE} PY=${PY}"
echo "REPO_ROOT=${REPO_ROOT}"
"${PY}" -c "import sys,numpy,yaml; print(sys.executable); print('numpy', numpy.__version__)"

chmod +x MCMC_implementation/scripts/run_stancomb_literature_campaign.sh
exec MCMC_implementation/scripts/run_stancomb_literature_campaign.sh
