# Literature: how others claim a PT “improvement”

**Status:** working note (2026-12-02)  
**Why:** Our equal-resource time-to-\(E^*\) tests are tying so far; need the metrics the field actually uses when PT wins, and when it does not.  
**Related:** `pt_temperature_ladder_literature.md`, `docs/benchmark_metrics.md`, `analyze_descent_diversity.py`

---

## 1. Two different “wins”

| Kind | What improves | Fair compare |
|------|---------------|--------------|
| **Platform / systems** | Wall time, throughput, scale-out of N replicas | Same science budget on better runtime |
| **Scientific PT** | Cold-chain mixing / mode coverage / ESS | Equal total proposals (or declared equal wall) vs independent chains |

Earl & Deem (2005) already separate these: PT’s *scientific* case is that \(M\) tempered replicas beat one cold chain run \(M\times\) longer, because hot replicas open phase space the cold chain cannot reach; the *systems* case is that replicas map cleanly onto clusters ([PCCP review](https://doi.org/10.1039/b509983h); [PDF](https://aiichironakano.github.io/cs653/Earl-ParallelTempering-PCCP05.pdf)).

Our coordinator already shows a **platform** signal (PT wall often lower than matched N-cold at the same rounds because of barrier/scheduling). That does **not** by itself prove better cold exploration.

---

## 2. Metrics the literature uses when PT “works”

### A. Round-trip / tunneling rate (PT-specific, gold for communication)

A **round trip** = a state (or replica label) travels cold → hot → cold (sometimes defined hot→cold→hot). Rate \(\tau\) = round trips per iteration (or per unit cost).

- Katzgraber et al. (2006); Lingenheil et al. (2009) — classic PT diagnostics.
- Syed et al. / non-reversible PT (JRSS-B): round trips per unit cost **correlate with ESS per unit cost**; used to tune communication independent of the local kernel ([PDF](https://academic.oup.com/jrsssb/article-pdf/84/2/321/49322405/jrsssb_84_2_321.pdf)).
- Bittner / “unleash PT” (2008): choose local sweeps between swaps from canonical autocorrelation so tunneling approaches the random-walk limit \(2(N-1)^2\) ([arXiv:0809.0571](https://arxiv.org/pdf/0809.0571)).

**Implication for us:** cold-label hops and `a_swap_by_edge` are weak proxies; a true **round-trip counter** is what papers optimize. Short pilots with ~17 cold hops / 400 rounds are in the “rate is noisy / near zero” regime MetricGate warns about.

### B. ESS / ESS per CPU-second (standard MCMC efficiency)

- Report **ESS of cold-chain functionals**, normalized by wall time or likelihood evaluations (equal-work).
- Ballnus et al. (BMC Syst Biol 2017): multi-chain / tempering methods win on exploration quality (EQ) and often on ESS/s even after paying for more likelihoods ([doi](https://doi.org/10.1186/s12918-017-0433-1)).
- Caution: ESS **overstates** quality if the chain is stuck in one mode; pair with multi-chain \(\hat{R}\) / mode-coverage (Tempering by Subsampling, [arXiv:1401.7145](https://arxiv.org/pdf/1401.7145)).

### C. Equilibration / first-passage time (closest to our time-to-\(E^*\))

- Machta (2009), *Strengths and Weaknesses of Parallel Tempering* ([arXiv:0908.0012](https://arxiv.org/pdf/0908.0012)):
  - **Double-well / barrier** landscapes: with \(R \sim \sqrt{\text{barrier}}\) replicas and \(O(1)\) swap rates, equilibration time drops from **exponential** in barrier height to **linear** — the textbook PT win.
  - **“Golf course”** landscapes (rare low-energy microstates, discontinuous in \(T\)): PT gives only **marginal** speedup.
- Vousden et al. (2016): adaptive ladders report **1.2–2.5×** efficiency vs a good geometric ladder (more vs a bad one) via better swap uniformity ([arXiv:1501.05823](https://arxiv.org/abs/1501.05823)).
- HSA-optimized spacings (e.g. LJ clusters): autocorrelation of temperature index improved up to ~**8×** on some systems, near-zero on hard ones (LJ75) even with nicer swap profiles ([PMC4262936](https://pmc.ncbi.nlm.nih.gov/articles/PMC4262936/)).
- **Laloy et al. (2016)** — PT + sequential geostatistical resampling for high-d categorical subsurface fields ([PDF](https://wp.unil.ch/linde-hydrogeophysics/files/2015/11/Laloy_et_al_awr_2016.pdf)): closest domain cousin to Stancomb. Independent SGR chains trap in local optima; PT-SGR reaches target data misfit **~5–8× faster vs mean** of 16 independent SGR trials, and at least as fast as the *best* SGR trial. They plot unit-\(T\) misfit trajectories (exactly our time-to-threshold idea) and require healthy swap AR (~20%+) with \(T_{\max}\) large enough (they used up to 6). Even then, 16–24 temps may be insufficient for full posterior coverage in 1–2 weeks.

Our **time-to-\(E^*\)** is a first-passage / descent proxy in the Machta / Laloy spirit. Literature expects a win when (1) barriers are temperable, (2) ladder supports diffusion (`a_swap` ~0.2), (3) runs are long enough for several round trips.

### D. Mode coverage / exploration quality

Papers often show: independent cold chains each freeze in different modes; PT cold visits several. That is a stronger scientific headline than final energy alone when energies look tied.

---

## 3. What “improvement” required in practice

Consensus prerequisites before claiming PT beat equal-resource N-cold:

1. **Healthy neighbor swaps** (~20–40%; Kone–Kofke / Atchadé ~0.234) with **no dead edges**.
2. **Hot enough \(T_{\max}\)** that hot replicas actually randomize / cross barriers (Earl & Deem; Machta).
3. **Long enough** that round-trip rate is measurable (not a 400-round pilot ending at the same shallow \(E\)).
4. Compare under **equal work**: same total proposals (our N-cold match) or ESS **per** CPU-second / likelihood.
5. Prefer diagnostics on the **cold label**: ESS, \(\hat{R}\), mode visits, round trips — not “hot `a_local` went up.”

---

## 4. Mapping onto this repo right now

| Observation | Literature reading |
|-------------|-------------------|
| Dense 4× T1.05: time-to-\(E^*\) **tie** | Mild \(T_{\max}\); descent may still be local-GD dominated (Machta: little help if not barrier-limited) |
| 6/8× r400 pilots: tie; \(E\gtrsim 133\mathrm{k}\); hard \(E^*\) inconclusive | Budget too short for deep first-passage; `a_swap` still thin (~0.08 on 8× pilot) → communication-limited |
| PT wall_s < N-cold wall_s at same rounds | **Platform** win (Earl & Deem systems point), not yet scientific mixing win |
| Next: 8× r2000 production | Needed for deeper \(E^*\) scan + enough iterations for round trips / ESS |

**Honest claim stack for poster:**

1. Platform: distributed PT runtime completes matched N-replica Stancomb budgets.
2. Ladder hygiene: dense cold end restores swaps vs sparse dead ladder.
3. Scientific PT gain: **pending** longer equal-budget runs + round-trip / ESS (time-to-\(E^*\) not yet supporting).

---

## 5. Suggested metric upgrades (after production)

1. Keep time-to-\(E^*\) (already shipped) on r2000 with thresholds the pilot never reached.
2. Add **round-trip rate** from cold-label / temperature-index trajectories.
3. Cold-chain **ESS** (or lag-1 autocorrelation of \(E\) / bed functionals) per \(10^5\) proposals vs N-cold best and mean.
4. Optional: bed RMS / mode proxy from `save_beds_every_rounds` snapshots.
