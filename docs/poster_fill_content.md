# Poster fill content (presentation-ready)

Use with the blank poster: **Equal-Resource Parallel Tempering for Distributed Stancomb Bed MCMC**.

**Honest framing:** Runtime + swap diagnostics are the win. Do **not** claim PT already beats matched multi-cold on final energy.

---

## Baseline & Motivation (4 bullets)

- Glacier bed inference (Stancomb Wills CRF) is expensive and multimodal; mixing matters.
- Parallel tempering (PT) can help, but only with a healthy temperature ladder and equal-resource controls.
- We built a distributed state-exchange runtime on HiPerGator: coordinator listens, workers dial out over TCP.
- Goal: validate swap machinery and ladder design under matched budgets (same replicas × rounds × proposals).

---

## Baseline Experiments & Results (table)

| Run | Rounds | Result |
|-----|--------|--------|
| Dual-cold `[1,1]` | 200 | Energy ↓; healthy `a_local` ~0.58 |
| Dual-cold matched `[1,1]` | 600 | Equal-resource control for PT r600 |
| 4× cold baseline | 2000 | Energy ~185k → ~111k; `a_local` ~0.58 |
| 6× / 8× cold pilots | 400 | Matched N-cold controls for literature ladders |

**Baseline visuals (insert):**  
`figures/dual_cold_stancomb_r200/dual_cold_stancomb_r200_trace.png`  
or four-replica baseline panel from `figures/four_replica_stancomb_r2000_T1.05/..._baseline.png`

---

## Experimental Setup (4 bullets)

- Science: Stancomb CRF via Niya `gstatsMCMC`; YAML-driven configs; CLI launcher.
- Exchange: neighbor odd/even temperature swaps (beds stay local).
- Diagnostics: `a_swap` (overall + per edge), cold-label flips, local Metropolis accept, energy traces.
- Literature target: neighbor swap acceptance ~20–40% (Kone & Kofke / Atchadé).

---

## Platform Improvements (table)

| PT ladder | Rounds | Swap acceptance |
|-----------|--------|-----------------|
| 2-rep `[1, 1.5]` | 200 | ~0.01 (dead) |
| 2-rep `[1, 1.2]` | 200 | ~0.01 (dead) |
| 2-rep `[1, 1.01]` | 200 | ~0.075 (late only) |
| 2-rep `[1, 1.01]` | 600 | **~0.51** (healthy) |
| 4-rep `[1, 1.05, 1.15, 1.35]` | 2000 | **~0.008** (froze ~r350) |
| 4-rep `[1, 1.01, 1.025, 1.05]` | 2000 | **~0.165** (mixing restored) |
| 8-rep literature pilot T1.20 | 400 | **~0.082** (pilot; denser ladder still refining) |

Update 6-rep pilot `a_swap` from `results/six_replica_stancomb_pt_r400_T1.12/summary.json` after pull.

**Bar chart already on poster:** keep the early 2-rep progression (0.01 / 0.01 / 0.075 / 0.51) — that story is clear.

---

## Validated Platform Behavior (figures to paste)

Prefer these PNGs (largest story arc):

1. **Dead → alive ladder:**  
   - Dead: `figures/four_replica_stancomb_r2000_T1.35/..._comparison.png`  
   - Alive: `figures/four_replica_stancomb_r2000_T1.05/..._comparison.png` or `..._pt_trace.png`
2. **2-rep swap health:**  
   `figures/pt_stancomb_r600_T1.01/pt_stancomb_r600_T1.01_trace.png`
3. **New pilot (after plot):**  
   `figures/six_replica_stancomb_r400_T1.12/..._comparison.png`  
   `figures/eight_replica_stancomb_r400_T1.20/..._comparison.png`

Caption idea: “Dense cold-end spacing restores neighbor swaps; sparse/hot ladders freeze.”

---

## Key Takeaway & Next Steps (3 bullets + box)

- Swap machinery and N-replica TCP runtime work on HiPerGator.
- Ladder spacing dominates: tiny ΔT swaps; useful tempering needs more rungs + denser cold end.
- Equal-resource N-cold baselines are mandatory — PT has not yet shown a decisive energy win vs matched cold.

**Bottom box:** Next: finish literature 6/8-rep production (r2000), tighten cold-edge `0–1` acceptance toward ~0.2, then GPU scale-up.
