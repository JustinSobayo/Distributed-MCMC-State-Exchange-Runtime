#!/usr/bin/env bash
# Run a YAML PT experiment inside the Apptainer image (deps baked in; code bind-mounted).
#
# Usage:
#   bash scripts/apptainer_run_pt.sh MCMC_implementation/configs/two_replica_pt_synthetic.yaml
#   bash scripts/apptainer_run_pt.sh path/to/config.yaml   # C++ coordinator is default
#
# Env:
#   SIF              — image path (default: containers/mcmc_pt.sif)
#   APPTAINER_BIN    — apptainer|singularity
#   EXTRA_BINDS      — extra --bind specs (comma-separated), e.g. /blue/gly4930:/blue/gly4930
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ $# -lt 1 ]]; then
  echo "usage: $0 CONFIG.yaml [extra args for run_two_replica_pt.py...]" >&2
  exit 2
fi

CONFIG="$1"
shift

SIF="${SIF:-${ROOT}/containers/mcmc_pt.sif}"
APPTAINER_BIN="${APPTAINER_BIN:-}"
if [[ -z "${APPTAINER_BIN}" ]]; then
  if command -v apptainer >/dev/null 2>&1; then
    APPTAINER_BIN=apptainer
  elif command -v singularity >/dev/null 2>&1; then
    APPTAINER_BIN=singularity
  else
    echo "error: apptainer/singularity not on PATH" >&2
    exit 127
  fi
fi

if [[ ! -f "${SIF}" ]]; then
  echo "error: image not found: ${SIF}" >&2
  echo "build first: bash scripts/apptainer_build.sh" >&2
  exit 1
fi

if [[ ! -f "${CONFIG}" ]]; then
  echo "error: config not found: ${CONFIG}" >&2
  exit 1
fi

# Bind the repo so workers/adapters resolve; keep writes (results/) on the host.
BINDS=("${ROOT}:${ROOT}")
if [[ -n "${EXTRA_BINDS:-}" ]]; then
  IFS=',' read -r -a extra <<< "${EXTRA_BINDS}"
  BINDS+=("${extra[@]}")
fi

BIND_ARGS=()
for b in "${BINDS[@]}"; do
  BIND_ARGS+=(--bind "$b")
done

echo "==> ${APPTAINER_BIN} exec ${SIF}"
echo "==> config=${CONFIG}"
exec "${APPTAINER_BIN}" exec \
  "${BIND_ARGS[@]}" \
  --pwd "${ROOT}" \
  --env "PYTHONPATH=${ROOT}/MCMC_implementation" \
  "${SIF}" \
  python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config "${CONFIG}" \
  "$@"
