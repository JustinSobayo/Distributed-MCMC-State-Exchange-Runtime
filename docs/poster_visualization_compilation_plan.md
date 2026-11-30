# Poster visualization compilation plan

**Owner:** Justin Sobayo  
**Date:** 2026-11-30  
**Poster shell:** Justin’s blank layout (UF / Gator Glaciology styling)  
**Science look reference:** Bakari Kerr et al. Stancomb MCMC poster (study-area maps, topography panels, MCMC diagram)

This plan tells you exactly which figures to paste where, which two temperature-exchange plots to keep, and what still needs exporting from Bakari’s assets.

---

## 1. Verdict: keep these two temperature-exchange figures

For the **middle-bottom** “compare two PT ladders” slot, keep the **matched 4-replica r2000 pair** — same N, same budget, clearest low vs high swap story:

| Role | File | Ladder | `a_swap` | Why |
|------|------|--------|----------|-----|
| **Low acceptance (dead)** | `assets/poster/pt_dead_ladder_T1.35.png` | `[1, 1.05, 1.15, 1.35]` | **≈0.008** | Cold-label worker ID (barely moves) + `a_swap` |
| **Higher acceptance (alive)** | `assets/poster/pt_dense_ladder_T1.05.png` | `[1, 1.01, 1.025, 1.05]` | **≈0.165** | Cold-label keeps flipping + healthier `a_swap` |
| **Preferred single panel** | `assets/poster/pt_ladder_compare_dead_vs_dense.png` | both | — | Side-by-side; easiest for the poster center |

Encoding (readable on a poster): **who holds T=1** over rounds, not 4 overlapping T step-lines.

Regenerate with: `python MCMC_implementation/scripts/plot_poster_pt_pair.py`

**Optional caption:** “Sparse/hot 4-rung ladder kills swaps; denser cold-end spacing restores neighbor exchange under equal resource.”

### Do **not** prioritize for that middle-bottom pair
- 6× / 8× r400 pilots (`a_swap≈0.09 / 0.08`) — useful backup, weaker contrast than T1.35 vs T1.05  
- 2-rep r600 alone — already told by the right-side bar chart (0.01→0.51)

If you prefer **comparison** panels (baseline vs PT cold) instead of PT-only traces, use the matching `*_comparison.png` files in the same folders.

---

## 2. Poster layout → figure map

### Left — Baseline & motivation (ONE bullet) + baseline visuals

**One bullet (suggested):**
> Stancomb–Wills bed inference is a multimodal, expensive CRF MCMC problem; we need better mixing and a distributed equal-resource PT runtime on HiPerGator.

**Baseline visuals (use Bakari’s assets — already in repo):**

| Paste | Source |
|-------|--------|
| Study area / “where I simulate” | `MCMC_implementation/figures/StancombWillsGlacierLocation.png` |
| Radar / region context (optional second) | `MCMC_implementation/figures/StancombWillsGlacierVisualization.png` |
| BedMachine / topography baseline panel | `MCMC_implementation/figures/Topographies.png` (includes BedMachine + chain panels) |

If you only have room for **one** baseline image under “Baseline visuals,” prefer **Topographies.png** (matches Bakari’s results style and the BedMachine thumbnail you attached). Put the location map as a small inset if space allows.

**Baseline experiments table (text, not a plot):**

| Run | Rounds | Result |
|-----|--------|--------|
| Dual-cold `[1,1]` | 200–600 | Healthy local accept; equal-resource control |
| 4× cold baseline | 2000 | Energy ~185k→~111k; `a_local`~0.58 |

Optional small energy curve: `figures/dual_cold_stancomb_r200/dual_cold_stancomb_r200_trace.png`

---

### Center — Architecture (already drawn) + experimental setup bullets

**Explain live** (no new figure required): coordinator listens → workers dial TCP → `RUN_BATCH` → barrier → neighbor swap → `SET_TEMPERATURE`.

**Experimental setup (4 short bullets):**
- YAML configs; CLI launcher; N workers as separate processes  
- Neighbor odd/even temperature exchange (beds local)  
- Matched budgets: N-cold baseline vs PT  
- Success metric for platform: neighbor `a_swap` ~0.2–0.4 (literature), not energy alone  

**MCMC + PT “what is it doing?” figure (if you need a method cartoon):**  
`MCMC_implementation/figures/MCMCDiagram.png` (Bakari/Niya large- vs small-scale MCMC).  
For PT specifically, the **two temperature traces** in §1 are the explanatory visual — they show dead vs working exchange.

---

### Center bottom — Two temperature visualizations (THE pair)

Paste side-by-side:

1. Low: `.../four_replica_stancomb_r2000_T1.35_pt_trace.png`  
2. Higher: `.../four_replica_stancomb_r2000_T1.05_pt_trace.png`

Crop tip: keep energy + temperature-assignment + swap-rate panels; drop wall-clock if cramped.

---

### Right — Platform improvements (after PT) + optional cold topography

**PT cold topography (sparse vs dense):** re-run both ladders with current code
(`logging.save_beds: true` dumps `results/<run>/beds/cold_bed.npy`), then:

```bash
python MCMC_implementation/scripts/plot_pt_cold_beds.py \
  --dead-dir results/four_replica_stancomb_pt_r2000_T1.35 \
  --dense-dir results/four_replica_stancomb_pt_r2000_T1.05 \
  --outfile assets/poster/pt_cold_beds_dead_vs_dense.png
```

Configs: `four_replica_stancomb_pt_T1.35.yaml` and `four_replica_stancomb_pt.yaml`.
Old campaigns did not save beds.

**Keep the existing bar chart** (0.01 / 0.01 / 0.075 / **0.51**) — that is the 2-replica swap-health story.

**Fill the table:**

| PT ladder | Rounds | Swap acceptance |
|-----------|--------|-----------------|
| `[1, 1.5]` / `[1, 1.2]` | 200 | ≈0.01 |
| `[1, 1.01]` | 200 | ≈0.075 |
| `[1, 1.01]` | 600 | **≈0.51** |
| 4-rep `[1,…,1.35]` | 2000 | **≈0.008** |
| 4-rep `[1,…,1.05]` | 2000 | **≈0.165** |

**Validated platform behavior box:**  
Prefer one of:
- T1.05 `*_comparison.png` (PT cold vs 4×T=1), or  
- `figures/pt_stancomb_r600_T1.01/pt_stancomb_r600_T1.01_trace.png`

Honest line: “Mixing restored; no decisive energy win vs matched multi-cold yet.”

---

### Conclusion (3 bullets)

- Distributed TCP PT runtime works on HiPerGator (listen/dial; N-replica odd/even).  
- Ladder spacing dominates swap health (dead sparse ladder vs dense cold end).  
- Next: literature 6/8-rep production, C++ control plane parity, GPU scale-up.

---

## 3. Compile checklist (do in order)

- [ ] Copy Bakari location + Topographies into the left “Baseline visuals” slot  
- [ ] Write the single motivation bullet  
- [ ] Paste **T1.35** + **T1.05** PT traces in center bottom (low vs higher `a_swap`)  
- [ ] Keep right-side swap-acceptance bar chart; fill table rows above  
- [ ] Architecture: leave as-is; practice 30-second oral explanation  
- [ ] Drop 6/8-rep pilot figures from the main poster (keep in appendix backup slides if needed)  
- [ ] Export final PDF/PPT at 48×36 landscape  

### Copy commands (optional staging under `assets/poster/`)

```powershell
cd "C:\Users\Justin S\Distributed-MCMC-State-Exchange-Runtime"
New-Item -ItemType Directory -Force -Path assets\poster | Out-Null
Copy-Item MCMC_implementation\figures\StancombWillsGlacierLocation.png assets\poster\
Copy-Item MCMC_implementation\figures\Topographies.png assets\poster\
Copy-Item figures\four_replica_stancomb_r2000_T1.35\four_replica_stancomb_r2000_T1.35_pt_trace.png assets\poster\pt_dead_ladder_T1.35.png
Copy-Item figures\four_replica_stancomb_r2000_T1.05\four_replica_stancomb_r2000_T1.05_pt_trace.png assets\poster\pt_dense_ladder_T1.05.png
Copy-Item figures\pt_stancomb_r600_T1.01\pt_stancomb_r600_T1.01_trace.png assets\poster\pt_swap_health_r600.png
```

---

## 4. Backup figures (not on main poster)

| Figure | Path | Use if asked |
|-------|------|----------------|
| 6-rep pilot | `figures/six_replica_stancomb_r400_T1.12/*` | Literature ladder pilot (`a_swap≈0.094`) |
| 8-rep pilot | `figures/eight_replica_stancomb_r400_T1.20/*` | Literature ladder pilot (`a_swap≈0.082`) |
| Mass flux bars | `MCMC_implementation/figures/MassFluxResiduals.png` | Bakari science baseline, not PT runtime |

---

## 5. Related docs

- Fill text: `docs/poster_fill_content.md`  
- Milestone handoff: `docs/poster_milestone_agent_handoff.md`  
- C++ next: `docs/cpp_state_communication_implementation_plan.md`
