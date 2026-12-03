#!/usr/bin/env bash
# Matched 24-replica CPU campaign for testing a hotter, denser PT ladder.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

PY="${PY:-python}"
CPP_BINARY="${CPP_BINARY:-${ROOT}/cpp_runtime/build/pt_coordinator}"
BASE_CFG="MCMC_implementation/configs/twentyfour_replica_stancomb_baseline_cold_r28800.yaml"
PT_CFG="MCMC_implementation/configs/twentyfour_replica_stancomb_pt_hot_r28800.yaml"
BASE_OUT="results/twentyfour_replica_stancomb_baseline_cold_r28800_T1.4match"
PT_OUT="results/twentyfour_replica_stancomb_pt_hot_r28800_T1.4"
LOG_DIR="${ROOT}/results/campaign_logs"
mkdir -p "$LOG_DIR" figures
STAMP="$(date +%Y%m%d_%H%M%S)"
LOG="${LOG_DIR}/cpp_hot_dense_pt_${STAMP}.log"

echo "hot/dense C++ PT campaign start $(date -Is) host=$(hostname)" | tee -a "$LOG"
echo "budget=24 replicas x 28800 rounds x 25 proposals = 17,280,000 proposals/workflow" | tee -a "$LOG"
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

# Keep both arms in one allocation to reduce cluster-to-cluster timing noise.
run_one "twentyfour_cold_r28800" "$BASE_CFG"
run_one "twentyfour_pt_hot_r28800" "$PT_CFG"

"$PY" MCMC_implementation/scripts/report_platform_wallclock.py \
  --baseline-dir "$BASE_OUT" \
  --pt-dir "$PT_OUT" \
  --outfile figures/platform_wallclock_twentyfour_hot_dense_cpp.json \
  2>&1 | tee -a "$LOG"

"$PY" MCMC_implementation/scripts/analyze_descent_diversity.py \
  --baseline-dir "$BASE_OUT" \
  --pt-dir "$PT_OUT" \
  --thresholds 150000,130000,120000,111000,105000,100000,90000 \
  --outfile figures/time_to_threshold_twentyfour_hot_dense_cpp.png \
  2>&1 | tee -a "$LOG"

"$PY" - "$PT_OUT/summary.json" <<'PY' 2>&1 | tee -a "$LOG"
import json
import sys

summary = json.load(open(sys.argv[1]))
rates = summary.get("a_swap_by_edge") or {}
print("===== LADDER DIAGNOSTIC =====")
print("overall a_swap:", summary.get("a_swap"))
for edge, rate in rates.items():
    verdict = "OK" if 0.20 <= float(rate) <= 0.40 else "TUNE"
    print(f"{edge}: {float(rate):.4f} {verdict}")
if rates:
    print("minimum edge rate:", min(float(rate) for rate in rates.values()))
print("Target: every edge near 0.20-0.40; inspect the analysis JSON for cold-label mobility and threshold speedups.")
PY

echo "hot/dense C++ PT campaign complete $(date -Is)" | tee -a "$LOG"
echo "platform metric: figures/platform_wallclock_twentyfour_hot_dense_cpp.json" | tee -a "$LOG"
echo "science metric: figures/time_to_threshold_twentyfour_hot_dense_cpp.json" | tee -a "$LOG"
