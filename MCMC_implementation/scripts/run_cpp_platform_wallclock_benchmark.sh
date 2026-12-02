#!/usr/bin/env bash
# Equal-budget platform wall-clock benchmark using the C++ TCP coordinator.
#
# Runs matched 6-replica Stancomb pilots (exchange OFF then ON) with dedicated
# *_cpp output dirs, then prints the resume wall-clock metric.
#
# Run on an HPG *compute* node (not login), from repo root:
#   sbatch slurm/cpp_platform_wallclock_benchmark.sh
# or:
#   export PY=/blue/gly4930/justinsobayo/mcmc_runtime/envs/gstatsMCMC/bin/python
#   bash MCMC_implementation/scripts/run_cpp_platform_wallclock_benchmark.sh
#
# Env:
#   PY          — python with science deps (default: python)
#   CPP_BINARY  — path to pt_coordinator (default: cpp_runtime/build/pt_coordinator)
#   SKIP_BUILD  — if 1, do not rebuild C++ coordinator
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

PY="${PY:-python}"
CPP_BINARY="${CPP_BINARY:-${ROOT}/cpp_runtime/build/pt_coordinator}"
SKIP_BUILD="${SKIP_BUILD:-0}"

LOG_DIR="${ROOT}/results/campaign_logs"
mkdir -p "$LOG_DIR" figures
STAMP="$(date +%Y%m%d_%H%M%S)"
LOG="${LOG_DIR}/cpp_platform_wallclock_${STAMP}.log"

BASE_CFG_SRC="MCMC_implementation/configs/six_replica_stancomb_baseline_cold_pilot_r400.yaml"
PT_CFG_SRC="MCMC_implementation/configs/six_replica_stancomb_pt_pilot_r400.yaml"
BASE_OUT="results/six_replica_stancomb_baseline_cold_r400_T1.12match_cpp"
PT_OUT="results/six_replica_stancomb_pt_r400_T1.12_cpp"
TMP_DIR="${ROOT}/results/campaign_logs/cpp_wallclock_cfgs_${STAMP}"
mkdir -p "$TMP_DIR"

echo "cpp platform wallclock start $(date -Is)" | tee -a "$LOG"
echo "hostname=$(hostname)  pwd=${ROOT}  PY=${PY}" | tee -a "$LOG"
echo "CPP_BINARY=${CPP_BINARY}" | tee -a "$LOG"

command -v "$PY" >/dev/null || { echo "PY not found: ${PY}" | tee -a "$LOG"; exit 127; }
"$PY" -c "import numpy, yaml" 2>&1 | tee -a "$LOG"

if [[ "${SKIP_BUILD}" != "1" ]]; then
  echo "building C++ coordinator..." | tee -a "$LOG"
  cmake -S cpp_runtime -B cpp_runtime/build -DCMAKE_BUILD_TYPE=Release 2>&1 | tee -a "$LOG"
  cmake --build cpp_runtime/build -j"$(nproc 2>/dev/null || echo 4)" 2>&1 | tee -a "$LOG"
fi
if [[ ! -x "${CPP_BINARY}" ]]; then
  echo "C++ binary missing/not executable: ${CPP_BINARY}" | tee -a "$LOG"
  exit 2
fi
"${CPP_BINARY}" --help >/dev/null 2>&1 || true
echo "using $(ls -l "${CPP_BINARY}")" | tee -a "$LOG"

# Write launch YAMLs that point at dedicated *_cpp output dirs (do not clobber old pilots).
"$PY" - <<PY
import yaml
from pathlib import Path

def rewrite(src: str, dst: Path, output_dir: str, name_suffix: str) -> None:
    cfg = yaml.safe_load(Path(src).read_text())
    cfg["experiment"]["name"] = cfg["experiment"]["name"] + name_suffix
    cfg["runtime"]["output_dir"] = output_dir
    dst.write_text(yaml.safe_dump(cfg, sort_keys=False))

rewrite("${BASE_CFG_SRC}", Path("${TMP_DIR}/baseline.yaml"), "${BASE_OUT}", "_cpp")
rewrite("${PT_CFG_SRC}", Path("${TMP_DIR}/pt.yaml"), "${PT_OUT}", "_cpp")
print("wrote ${TMP_DIR}/baseline.yaml -> ${BASE_OUT}")
print("wrote ${TMP_DIR}/pt.yaml -> ${PT_OUT}")
PY

run_one () {
  local label="$1"
  local cfg="$2"
  echo "" | tee -a "$LOG"
  echo "===== START ${label}  $(date -Is) =====" | tee -a "$LOG"
  echo "config=${cfg}  coordinator=cpp" | tee -a "$LOG"
  # Record process wall as a second check (Slurm-job-local elapsed for this process tree).
  local t0 t1
  t0="$(date +%s)"
  "${PY}" MCMC_implementation/scripts/run_two_replica_pt.py \
    --config "$cfg" \
    --coordinator cpp \
    --cpp-binary "${CPP_BINARY}" \
    2>&1 | tee -a "$LOG"
  t1="$(date +%s)"
  echo "===== DONE  ${label}  $(date -Is)  process_wall_s=$((t1 - t0)) =====" | tee -a "$LOG"
}

# Same node, back-to-back: baseline then PT (matched 6× r400).
run_one "six_baseline_cold_r400_cpp" "${TMP_DIR}/baseline.yaml"
run_one "six_pt_r400_cpp" "${TMP_DIR}/pt.yaml"

echo "" | tee -a "$LOG"
echo "===== METRICS  $(date -Is) =====" | tee -a "$LOG"
"${PY}" MCMC_implementation/scripts/report_platform_wallclock.py \
  --baseline-dir "${BASE_OUT}" \
  --pt-dir "${PT_OUT}" \
  --outfile "figures/platform_wallclock_six_r400_cpp.json" \
  2>&1 | tee -a "$LOG"

echo "" | tee -a "$LOG"
echo "optional science check (time-to-E*):" | tee -a "$LOG"
"${PY}" MCMC_implementation/scripts/analyze_descent_diversity.py \
  --pt-dir "${PT_OUT}" \
  --baseline-dir "${BASE_OUT}" \
  --thresholds 150000,130000,120000,111000 \
  --outfile figures/time_to_threshold_six_r400_cpp.png \
  2>&1 | tee -a "$LOG" || true

echo "cpp platform wallclock complete $(date -Is)  log=${LOG}" | tee -a "$LOG"
echo "primary metric JSON: figures/platform_wallclock_six_r400_cpp.json"
