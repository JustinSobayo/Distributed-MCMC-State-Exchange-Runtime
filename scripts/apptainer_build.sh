#!/usr/bin/env bash
# Build containers/mcmc_pt.sif from containers/mcmc_pt.def (HPG / Linux).
#
# Prefer a compute node. Login nodes may throttle or disallow fakeroot builds.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DEF="${DEF:-containers/mcmc_pt.def}"
SIF="${SIF:-containers/mcmc_pt.sif}"
APPTAINER_BIN="${APPTAINER_BIN:-}"

if [[ -z "${APPTAINER_BIN}" ]]; then
  if command -v apptainer >/dev/null 2>&1; then
    APPTAINER_BIN=apptainer
  elif command -v singularity >/dev/null 2>&1; then
    APPTAINER_BIN=singularity
  else
    echo "error: apptainer/singularity not on PATH (try: module load apptainer)" >&2
    exit 127
  fi
fi

echo "==> building ${SIF} from ${DEF} with ${APPTAINER_BIN}"
mkdir -p "$(dirname "${SIF}")"

# fakeroot is the usual unprivileged path on HPG; drop if your site requires sudo.
BUILD_FLAGS=(build)
if [[ "${APPTAINER_NO_FAKEROOT:-0}" != "1" ]]; then
  BUILD_FLAGS+=(--fakeroot)
fi

"${APPTAINER_BIN}" "${BUILD_FLAGS[@]}" "${SIF}" "${DEF}"
echo "==> done: ${SIF}"
"${APPTAINER_BIN}" exec "${SIF}" python -c "import numpy, yaml, gstatsim; print('image smoke ok')"
