#!/usr/bin/env bash
# Matched CUDA N-cold → PT benchmark using the C++ TCP coordinator.
# STAGE=smoke uses 2 GPUs/r40; STAGE=six uses 6 GPUs/r400.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

PY="${PY:-python}"
STAGE="${STAGE:-smoke}"
CPP_BINARY="${CPP_BINARY:-${ROOT}/cpp_runtime/build/pt_coordinator}"
LOG_DIR="${ROOT}/results/campaign_logs"
mkdir -p "$LOG_DIR" figures
STAMP="$(date +%Y%m%d_%H%M%S)"
LOG="${LOG_DIR}/gpu_pt_${STAGE}_${STAMP}.log"

case "$STAGE" in
  smoke)
    N=2
    BASE_CFG="MCMC_implementation/configs/two_replica_stancomb_baseline_cold_cuda_smoke.yaml"
    PT_CFG="MCMC_implementation/configs/two_replica_stancomb_pt_cuda_smoke.yaml"
    BASE_OUT="results/two_replica_stancomb_baseline_cold_cuda_smoke_r40"
    PT_OUT="results/two_replica_stancomb_pt_cuda_smoke_r40"
    METRICS_OUT="figures/platform_wallclock_two_r40_cuda.json"
    ;;
  six)
    N=6
    BASE_CFG="MCMC_implementation/configs/six_replica_stancomb_baseline_cold_cuda_r400.yaml"
    PT_CFG="MCMC_implementation/configs/six_replica_stancomb_pt_cuda_r400.yaml"
    BASE_OUT="results/six_replica_stancomb_baseline_cold_cuda_r400_T1.12match"
    PT_OUT="results/six_replica_stancomb_pt_cuda_r400_T1.12"
    METRICS_OUT="figures/platform_wallclock_six_r400_cuda.json"
    ;;
  *)
    echo "STAGE must be smoke or six" >&2
    exit 2
    ;;
esac

echo "GPU PT benchmark start $(date -Is) stage=${STAGE} replicas=${N}" | tee -a "$LOG"
echo "host=$(hostname) CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-unset}" | tee -a "$LOG"
"$PY" - <<'PY' 2>&1 | tee -a "$LOG"
import torch
print("torch", torch.__version__)
print("cuda_available", torch.cuda.is_available())
print("visible_gpu_count", torch.cuda.device_count())
for i in range(torch.cuda.device_count()):
    print(i, torch.cuda.get_device_name(i))
if not torch.cuda.is_available():
    raise SystemExit("CUDA is unavailable in this allocation")
PY

VISIBLE="$("$PY" -c 'import torch; print(torch.cuda.device_count())')"
if (( VISIBLE < N )); then
  echo "need ${N} visible GPUs; torch sees ${VISIBLE}" | tee -a "$LOG"
  exit 2
fi

cmake -S cpp_runtime -B cpp_runtime/build -DCMAKE_BUILD_TYPE=Release 2>&1 | tee -a "$LOG"
cmake --build cpp_runtime/build -j"$(nproc 2>/dev/null || echo 4)" 2>&1 | tee -a "$LOG"

run_one () {
  local label="$1" cfg="$2"
  echo "===== START ${label} $(date -Is) =====" | tee -a "$LOG"
  "$PY" MCMC_implementation/scripts/run_two_replica_pt.py \
    --config "$cfg" --cpp-binary "$CPP_BINARY" 2>&1 | tee -a "$LOG"
  echo "===== DONE ${label} $(date -Is) =====" | tee -a "$LOG"
}

# Same allocation and devices, back-to-back, matched proposal budget.
run_one "${N}x_cuda_cold" "$BASE_CFG"
run_one "${N}x_cuda_pt" "$PT_CFG"

"$PY" MCMC_implementation/scripts/report_platform_wallclock.py \
  --baseline-dir "$BASE_OUT" \
  --pt-dir "$PT_OUT" \
  --outfile "$METRICS_OUT" 2>&1 | tee -a "$LOG"

"$PY" MCMC_implementation/scripts/analyze_descent_diversity.py \
  --baseline-dir "$BASE_OUT" \
  --pt-dir "$PT_OUT" \
  --thresholds 150000,130000,120000,111000 \
  --outfile "figures/time_to_threshold_${STAGE}_cuda.png" 2>&1 | tee -a "$LOG"

echo "GPU PT benchmark complete $(date -Is) metrics=${METRICS_OUT}" | tee -a "$LOG"
