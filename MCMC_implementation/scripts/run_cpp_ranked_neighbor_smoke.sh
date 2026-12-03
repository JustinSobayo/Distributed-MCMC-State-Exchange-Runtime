#!/usr/bin/env bash
# Short PT-only check that every proposed exchange joins adjacent current
# temperature ranks, including after accepted labels move between workers.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

PY="${PY:-python}"
CPP_BINARY="${CPP_BINARY:-${ROOT}/cpp_runtime/build/pt_coordinator}"
CFG="MCMC_implementation/configs/six_replica_stancomb_pt_ranked_smoke_r2000.yaml"
OUT="results/six_replica_stancomb_pt_ranked_smoke_r2000_T1.12"
LOG_DIR="${ROOT}/results/campaign_logs"
mkdir -p "$LOG_DIR"
STAMP="$(date +%Y%m%d_%H%M%S)"
LOG="${LOG_DIR}/cpp_ranked_neighbor_smoke_${STAMP}.log"

echo "ranked-neighbor smoke start $(date -Is) host=$(hostname)" | tee -a "$LOG"
echo "budget=6 replicas x 2000 rounds x 25 proposals = 300,000 proposals" | tee -a "$LOG"

cmake -S cpp_runtime -B cpp_runtime/build -DCMAKE_BUILD_TYPE=Release 2>&1 | tee -a "$LOG"
cmake --build cpp_runtime/build -j"$(nproc 2>/dev/null || echo 4)" 2>&1 | tee -a "$LOG"

"$PY" MCMC_implementation/scripts/run_two_replica_pt.py \
  --config "$CFG" --cpp-binary "$CPP_BINARY" 2>&1 | tee -a "$LOG"

"$PY" - "$OUT/summary.json" "$OUT/round_metrics.json" <<'PY' 2>&1 | tee -a "$LOG"
import json
import sys

summary = json.load(open(sys.argv[1]))
rows = json.load(open(sys.argv[2]))
temperatures = sorted(float(value) for value in summary["temperatures_initial"])

assert summary.get("swap_edge_basis") == "temperature_rank", summary.get("swap_edge_basis")
events = 0
non_neighbor_worker_events = 0
for row in rows:
    for swap in row.get("swaps") or []:
        rank_i = int(swap["rank_i"])
        rank_j = int(swap["rank_j"])
        assert rank_j == rank_i + 1, swap
        assert abs(float(swap["temperature_i"]) - temperatures[rank_i]) < 1e-9, swap
        assert abs(float(swap["temperature_j"]) - temperatures[rank_j]) < 1e-9, swap
        assert swap["edge"] == f"{rank_i}-{rank_j}", swap
        events += 1
        if abs(int(swap["i"]) - int(swap["j"])) != 1:
            non_neighbor_worker_events += 1

expected_edges = {f"{rank}-{rank + 1}" for rank in range(len(temperatures) - 1)}
attempted_edges = set((summary.get("swap_attempts_by_edge") or {}).keys())
assert expected_edges == attempted_edges, (expected_edges - attempted_edges, attempted_edges - expected_edges)
assert non_neighbor_worker_events > 0, "temperature labels never moved enough to exercise ranked pairing"

cold_workers = [int(row["cold_worker"]) for row in rows]
cold_hops = sum(left != right for left, right in zip(cold_workers, cold_workers[1:]))
rates = summary.get("a_swap_by_edge") or {}

print("===== RANKED-NEIGHBOR VERIFICATION =====")
print("PASS: every exchange proposal used adjacent current temperature ranks")
print("swap events checked:", events)
print("events requiring non-neighbor worker IDs:", non_neighbor_worker_events)
print("overall a_swap:", summary.get("a_swap"))
print("cold-label hops:", cold_hops)
print("unique cold workers:", len(set(cold_workers)))
for edge in sorted(rates, key=lambda value: int(value.split("-")[0])):
    print(f"temperature-rank edge {edge}: {float(rates[edge]):.4f}")
PY

echo "ranked-neighbor smoke complete $(date -Is)" | tee -a "$LOG"
