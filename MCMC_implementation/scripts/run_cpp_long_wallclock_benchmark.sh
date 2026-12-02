#!/usr/bin/env bash
# Long six-replica CPU benchmark through the C++ TCP coordinator.
# Each workflow performs 4.32M proposals and is expected to spend ~30 minutes
# in active coordinator rounds based on the prior r400 HiPerGator measurement.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

PY="${PY:-python}"
CPP_BINARY="${CPP_BINARY:-${ROOT}/cpp_runtime/build/pt_coordinator}"
BASE_CFG="MCMC_implementation/configs/six_replica_stancomb_baseline_cold_long_r7200.yaml"
PT_CFG="MCMC_implementation/configs/six_replica_stancomb_pt_long_r7200.yaml"
BASE_OUT="results/six_replica_stancomb_baseline_cold_long_r7200_T1.12match"
PT_OUT="results/six_replica_stancomb_pt_long_r7200_T1.12"
LOG_DIR="${ROOT}/results/campaign_logs"
mkdir -p "$LOG_DIR" figures
STAMP="$(date +%Y%m%d_%H%M%S)"
LOG="${LOG_DIR}/cpp_long_wallclock_${STAMP}.log"

echo "long C++ benchmark start $(date -Is) host=$(hostname)" | tee -a "$LOG"
echo "budget=6 replicas x 7200 rounds x 100 proposals = 4,320,000 proposals/workflow" | tee -a "$LOG"
"$PY" -c "import numpy,yaml; print('python ready')" 2>&1 | tee -a "$LOG"

cmake -S cpp_runtime -B cpp_runtime/build -DCMAKE_BUILD_TYPE=Release 2>&1 | tee -a "$LOG"
cmake --build cpp_runtime/build -j"$(nproc 2>/dev/null || echo 4)" 2>&1 | tee -a "$LOG"

run_one () {
  local label="$1" cfg="$2"
  local start end
  echo "===== START ${label} $(date -Is) =====" | tee -a "$LOG"
  start="$(date +%s)"
  "$PY" MCMC_implementation/scripts/run_two_replica_pt.py \
    --config "$cfg" --cpp-binary "$CPP_BINARY" 2>&1 | tee -a "$LOG"
  end="$(date +%s)"
  echo "===== DONE ${label} $(date -Is) process_wall_s=$((end-start)) =====" | tee -a "$LOG"
}

# Matched workflows run back-to-back in one allocation.
run_one "six_cold_long_r7200" "$BASE_CFG"
run_one "six_pt_long_r7200" "$PT_CFG"

"$PY" MCMC_implementation/scripts/report_platform_wallclock.py \
  --baseline-dir "$BASE_OUT" \
  --pt-dir "$PT_OUT" \
  --outfile figures/platform_wallclock_six_long_r7200_cpp.json \
  2>&1 | tee -a "$LOG"

"$PY" MCMC_implementation/scripts/analyze_descent_diversity.py \
  --baseline-dir "$BASE_OUT" \
  --pt-dir "$PT_OUT" \
  --thresholds 150000,130000,120000,111000,105000,100000,90000 \
  --outfile figures/time_to_threshold_six_long_r7200_cpp.png \
  2>&1 | tee -a "$LOG"

echo "long C++ benchmark complete $(date -Is)" | tee -a "$LOG"
echo "platform metric: figures/platform_wallclock_six_long_r7200_cpp.json" | tee -a "$LOG"
