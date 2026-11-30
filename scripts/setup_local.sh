#!/usr/bin/env bash
# Fast local setup: create gstatsMCMC env and verify a tiny synthetic PT smoke.
# Usage (from repo root):
#   bash scripts/setup_local.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ENV_NAME="${ENV_NAME:-gstatsMCMC}"
PYTHON_BIN="${PYTHON_BIN:-}"

echo "==> repo: ${ROOT}"

if command -v conda >/dev/null 2>&1; then
  if conda env list | awk '{print $1}' | grep -qx "${ENV_NAME}"; then
    echo "==> conda env '${ENV_NAME}' already exists"
  else
    echo "==> creating conda env from MCMC_implementation/environment.yml"
    conda env create -f MCMC_implementation/environment.yml
  fi
  # shellcheck disable=SC1091
  eval "$(conda shell.bash hook)"
  conda activate "${ENV_NAME}"
  PYTHON_BIN="$(command -v python)"
elif [[ -n "${PYTHON_BIN}" ]]; then
  echo "==> using PYTHON_BIN=${PYTHON_BIN}"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
  echo "==> no conda; using ${PYTHON_BIN} + pip"
  "${PYTHON_BIN}" -m pip install -r requirements.txt
  "${PYTHON_BIN}" -m pip install -r MCMC_implementation/requirements-baseline.txt
else
  echo "error: need conda or python3 on PATH" >&2
  exit 1
fi

echo "==> python: ${PYTHON_BIN}"
"${PYTHON_BIN}" -c "import numpy, yaml; print('imports ok')"

export PYTHONPATH="${ROOT}/MCMC_implementation${PYTHONPATH:+:${PYTHONPATH}}"

echo "==> synthetic 2-replica PT smoke (5 rounds)"
"${PYTHON_BIN}" MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/two_replica_pt_synthetic.yaml

echo ""
echo "Setup complete."
echo "  conda activate ${ENV_NAME}   # if you used conda"
echo "  export PYTHONPATH=${ROOT}/MCMC_implementation"
echo "  python MCMC_implementation/scripts/run_two_replica_pt.py --config MCMC_implementation/configs/two_replica_baseline_cold.yaml"
