#!/usr/bin/env bash
# Literature ladder campaign (Predescu geometric; ~20–23% neighbor swaps).
#
# Stages:
#   pilot       — 6× and 8× r400 PT + matched N-cold (ladder health)
#   production  — 8× r2000 PT + matched 8-cold (presentation showpiece)
#   six_prod    — optional 6× r2000 PT + matched 6-cold
#   all         — pilot then production (default)
#
# Run on an HPG *compute* node (not login). Prefer:
#   sbatch slurm/stancomb_literature_campaign.sh
# or interactive srun + nohup of this script.
#
# Env:
#   PY          — python with gstatsMCMC deps (default: python)
#   STAGE       — pilot|production|six_prod|all (default: all)
#   SKIP_BASELINE — if 1, run PT configs only
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

STAGE="${STAGE:-all}"
SKIP_BASELINE="${SKIP_BASELINE:-0}"
PY="${PY:-python}"

LOG_DIR="${ROOT}/results/campaign_logs"
mkdir -p "$LOG_DIR"
STAMP="$(date +%Y%m%d_%H%M%S)"
LOG="${LOG_DIR}/stancomb_literature_campaign_${STAGE}_${STAMP}.log"

echo "campaign start $(date -Is)  stage=${STAGE}  log=${LOG}" | tee -a "$LOG"
echo "hostname=$(hostname)  pwd=${ROOT}  PY=${PY}" | tee -a "$LOG"
command -v "$PY" >/dev/null || { echo "PY not found: ${PY}" | tee -a "$LOG"; exit 127; }
"$PY" -c "import numpy, yaml" 2>&1 | tee -a "$LOG"

run_one () {
  local label="$1"
  local cfg="$2"
  echo "" | tee -a "$LOG"
  echo "===== START ${label}  $(date -Is) =====" | tee -a "$LOG"
  echo "config=${cfg}" | tee -a "$LOG"
  "${PY}" MCMC_implementation/scripts/run_two_replica_pt.py --config "$cfg" 2>&1 | tee -a "$LOG"
  echo "===== DONE  ${label}  $(date -Is) =====" | tee -a "$LOG"
}

run_pair () {
  local base_label="$1" base_cfg="$2" pt_label="$3" pt_cfg="$4"
  if [[ "${SKIP_BASELINE}" != "1" ]]; then
    run_one "${base_label}" "${base_cfg}"
  fi
  run_one "${pt_label}" "${pt_cfg}"
}

run_pilot () {
  run_pair \
    "six_replica_baseline_cold_r400_T1.12match" \
    "MCMC_implementation/configs/six_replica_stancomb_baseline_cold_pilot_r400.yaml" \
    "six_replica_pt_r400_T1.12" \
    "MCMC_implementation/configs/six_replica_stancomb_pt_pilot_r400.yaml"
  run_pair \
    "eight_replica_baseline_cold_r400_T1.20match" \
    "MCMC_implementation/configs/eight_replica_stancomb_baseline_cold_pilot_r400.yaml" \
    "eight_replica_pt_r400_T1.20" \
    "MCMC_implementation/configs/eight_replica_stancomb_pt_pilot_r400.yaml"
}

run_production () {
  run_pair \
    "eight_replica_baseline_cold_r2000_T1.20match" \
    "MCMC_implementation/configs/eight_replica_stancomb_baseline_cold.yaml" \
    "eight_replica_pt_r2000_T1.20" \
    "MCMC_implementation/configs/eight_replica_stancomb_pt.yaml"
}

run_six_prod () {
  run_pair \
    "six_replica_baseline_cold_r2000_T1.12match" \
    "MCMC_implementation/configs/six_replica_stancomb_baseline_cold.yaml" \
    "six_replica_pt_r2000_T1.12" \
    "MCMC_implementation/configs/six_replica_stancomb_pt.yaml"
}

case "${STAGE}" in
  pilot) run_pilot ;;
  production) run_production ;;
  six_prod) run_six_prod ;;
  all) run_pilot; run_production ;;
  *)
    echo "unknown STAGE=${STAGE} (use pilot|production|six_prod|all)" | tee -a "$LOG"
    exit 2
    ;;
esac

echo "" | tee -a "$LOG"
echo "campaign complete $(date -Is)  stage=${STAGE}" | tee -a "$LOG"
echo "inspect summary.json a_swap / a_swap_by_edge under results/*_replica_stancomb_*" | tee -a "$LOG"
echo "plot example:" | tee -a "$LOG"
echo "  \${PY} MCMC_implementation/scripts/plot_four_replica_stancomb.py \\" | tee -a "$LOG"
echo "    --baseline-dir results/eight_replica_stancomb_baseline_cold_r2000_T1.20match \\" | tee -a "$LOG"
echo "    --pt-dir results/eight_replica_stancomb_pt_r2000_T1.20 \\" | tee -a "$LOG"
echo "    --output-dir figures/eight_replica_stancomb_r2000_T1.20 \\" | tee -a "$LOG"
echo "    --stem eight_replica_stancomb_r2000_T1.20" | tee -a "$LOG"
