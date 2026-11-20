# Literature note: setting temperatures for parallel tempering

**Status:** working note (2026-11-12)  
**Why:** Stancomb 4-replica `[1.0, 1.05, 1.15, 1.35]` froze (`a_swap≈0.008`); need evidence-based ladder / swap targets.  
**Related:** `pt_next_steps_ladder_and_gpu.md`, four-replica configs, `a_swap_by_edge` in `summary.json`

---

## 1. Two accept rates (do not conflate)

| Quantity | Controls | Typical target |
| --- | --- | --- |
| Neighbor **swap** rate `a_swap` (per edge) | Temperature spacing / ladder | **~0.20–0.23** (practice band ~0.2–0.4) |
| Local Metropolis `a_local` | Proposal / block update at fixed \(T\) | Often ~0.2–0.5; Stancomb CRF ~0.5–0.6 is already healthy |

Raising \(T\) makes local uphill moves easier (\(\exp(-\Delta E / T)\)). That is **not** a substitute for tuning the ladder. Cold-chain `a_local` is tuned via **proposal scale / block size**, not by stretching \(T_\max\).

---

## 2. Canonical results on temperature spacing

### Kone & Kofke (2005) — ~20% swap rule

- Paper: *Selection of temperature intervals for parallel-tempering simulations*, J. Chem. Phys. ([doi](https://doi.org/10.1063/1.1917749); [PDF](https://www2.stat.duke.edu/~scs/Courses/Stat376/Papers/TemperAnneal/TempLadder/KoneJCP2005.pdf)).
- Under (piecewise) constant heat capacity, mean swap acceptance depends mainly on the **temperature ratio** of neighbors.
- Optimize diffusion of a replica through temperature space → heuristic: space neighbors so ~**20%** of swap attempts accept.
- Result is surprisingly insensitive to \(C_V\); tune each pair during equilibration if \(C_V\) varies.

### Atchadé, Roberts & Rosenthal (2011) — 0.234 for MCMCMC

- Paper: *Towards optimal scaling of metropolis-coupled MCMC* ([PDF](https://probability.ca/jeff/ftpdir/mcmcmc.pdf)).
- In a high-dimensional scaling limit, maximizing expected squared jumping distance (ESJD) in inverse-temperature space → optimal neighbor swap acceptance ≈ **0.234**.
- Same number as the classic optimal RWM acceptance rate (not a coincidence of scaling arguments).
- Geometric spacing in \(\beta\) is optimal when the information / Fisher-like scale behaves a certain way (\(I(\beta)\propto\beta^{-2}\)); otherwise **non-uniform** gaps are better.

### Empirical robustness of 0.234

- Syed et al. / follow-ons summarizing practice: constructing ladders so adjacent swap acceptance ≈ 0.234 remains a **viable strategy** beyond the strict i.i.d. high-d assumptions ([arXiv:2408.06894](https://arxiv.org/html/2408.06894v3)).

**Our metric already supports this:** use `a_swap_by_edge` in PT `summary.json` and aim each edge toward ~0.2–0.4.

---

## 3. Geometric ladders and system size

**Default construction** when \(C_V\) is roughly flat:

\[
T_i = T_{\min}\, r^{i},\quad i=0,\ldots,N-1
\]

or geometric in \(\beta_i = 1/T_i\). `ptemcee`’s `make_ladder` builds geometric \(\beta\) ladders aimed at ~**25%** swaps for Gaussian-like targets ([source](https://github.com/willvousden/ptemcee/blob/master/ptemcee/sampler.py)).

**System-size warning (Kofke):** energy scale ~\(N\), fluctuation width ~\(\sqrt{N}\). Larger problems (Stancomb 500×500) have **narrower relative energy histograms** → neighbors need to be **closer**, or you need **more rungs**, for the same \(T_\max\). Stretching a 4-rung ladder to high \(T_\max\) is exactly how swaps die.

---

## 4. Adaptive temperature selection

### Vousden, Farr & Mandel (2016)

- *Dynamic temperature selection for parallel tempering in MCMC*, MNRAS ([doi](https://doi.org/10.1093/mnras/stv2422); [arXiv:1501.05823](https://arxiv.org/abs/1501.05823)).
- Adapt log-gaps \(S_i = \log(T_i - T_{i-1})\) so **neighbor swap rates become uniform** across the ladder.
- Fix cold (\(T=1\)) and hot end (\(T_\max\) or \(T=\infty\)); only move intermediates; decay adaptation so asymptotics stay valid.
- Reported efficiency gains ~**1.2–2.5×** vs a good geometric ladder, more vs a bad one.
- Implemented in astronomy stacks (`ptemcee`).

### Other adaptive PT

- Miasojedow, Moulines & Vihola — adaptive parallel tempering ([arXiv:1205.1076](https://arxiv.org/abs/1205.1076)).

**Repo implication:** fixed geometric / hand-tuned ladders first (what we do now); Vousden-style adaptation is the natural **Phase C** after N-replica PT is measurable.

---

## 5. How hot should \(T_\max\) be?

Literature consensus is qualitative:

- Hot replicas must flatten the landscape enough to **cross barriers / modes**.
- In Bayesian PT, \(\beta\to 0\) (prior-like) is a common hot end when using adaptive spacing.
- **Too hot + too few rungs** → near-zero `a_swap` (our T1.35 four-replica failure).
- **Too mild** (e.g. only \(T\in\{1, 1.01\}\)) → healthy swaps, little extra exploration.

Rule of thumb used in practice:

1. Pick a \(T_\max\) that actually helps exploration (diagnostics: mode visits, energy variance at hot end).
2. Choose **number of rungs** so neighbors hit ~0.23 swaps — **add replicas**, don’t just widen gaps.
3. Prefer denser spacing **near the cold end** if \(C_V\) or roughness is higher there.

---

## 6. Local-chain acceptance (brief)

- Optimal scaling for random-walk Metropolis in high dimension again centers near **0.234** acceptance (Roberts et al. line of work; same Atchadé–Roberts–Rosenthal scaling family).
- Structured proposals (CRF block updates) need not sit at 0.234; **stable `a_local` with mixing** matters more.
- Our Stancomb cold `a_local≈0.55–0.6` is acceptable; do **not** “fix” it by heating the cold chain.

---

## 7. Map onto this project’s evidence

| Ladder | Observation | Lit reading |
| --- | --- | --- |
| 2-rep `[1.0, 1.01]` | High `a_swap`, many cold flips | Gaps fine; \(T_\max\) likely too mild for hard exploration |
| 4-rep `[1.0, 1.05, 1.15, 1.35]` | `a_swap≈0.008`, freeze after ~350 | Gaps too wide for Stancomb energy scale |
| 4-rep `[1.0, 1.02, 1.05, 1.10]` (current) | Pilot denser / milder \(T_\max\) | Correct first response to Kone/Atchadé |

**Success criteria for the next campaign**

1. Each edge in `a_swap_by_edge` in **~0.2–0.4** (or clearly moving that way).  
2. Temperature assignments keep changing **after** burn-in (no freeze).  
3. Only then compare PT cold-label energy / mixing vs matched N-cold baseline.

If `a_swap` is still low at T1.10: **add rungs** (6–8) with geometric ratio near 1.02–1.03, rather than raising \(T_\max\) alone.  
If swaps are healthy but exploration is weak: raise \(T_\max\) **and** add rungs together.

---

## 8. Recommended workflow (ops)

1. Short matched pilots; watch `a_swap_by_edge` every few hundred rounds.  
2. Hand-adjust neighbor ratios toward ~0.23 (Kone / Atchadé).  
3. Archive + plot vs N-cold baseline before claiming PT helps.  
4. Implement Vousden adaptation on the coordinator once fixed ladders are understood.  
5. GPU scale-up after the ladder logic is right (`pt_next_steps_ladder_and_gpu.md`).

---

## 9. Key citations (quick list)

1. Kone & Kofke (2005), J. Chem. Phys. — ~20% swap spacing heuristic.  
2. Atchadé, Roberts & Rosenthal (2011) — optimal MCMCMC swap rate ≈ 0.234.  
3. Vousden, Farr & Mandel (2016), MNRAS / arXiv:1501.05823 — adaptive uniform neighbor acceptance.  
4. Miasojedow et al. (2012), arXiv:1205.1076 — adaptive PT.  
5. Empirical note on 0.234 generalizability — arXiv:2408.06894.  
6. `ptemcee` geometric ladder aimed at ~25% swaps — practical astronomy default.

---

## 10. One-line takeaway

**Tune neighbor temperature gaps to ~20–23% swap acceptance (add rungs for large Stancomb beds); keep local proposal tuning separate; adapt the ladder only after fixed schedules are measurable.**
