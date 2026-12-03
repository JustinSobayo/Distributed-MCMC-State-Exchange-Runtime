# Benchmark metrics glossary

Canonical definitions for every quantity we track when comparing baselines
(Bakari-style single-chain, synthetic cold, equal-resource dual-cold) to
parallel tempering (PT). Dated run folders under `benchmarks/` should only
**store results**; this file is the meaning of the columns.

Related: [`single_chain_baseline.md`](single_chain_baseline.md),
[`python_pt_coordinator.md`](python_pt_coordinator.md),
[`benchmarks/README.md`](../benchmarks/README.md).

---

## What we are measuring (and what we are not)

**Primary scientific question:** Does temperature-exchange PT improve
**cold-chain** (\(T=1\)) exploration relative to an equal-resource run
without PT?

**Not the primary score:** Hot-replica local acceptance going up (expected
when \(T>1\)), or raw wall-clock alone without a fixed proposal budget.

**Systems question (separate):** Does the coordinator/worker TCP path
complete rounds with acceptable overhead on HiPerGator?

---

## Core metrics

### Wall time (`wall_s`, `batch_wall_s`, `t_coord_ms`, `t_compute_ms`)

**Wall time** is elapsed **clock** time from start to finish (or per batch /
round): how long you waited, not “CPU seconds × cores.”

| Field (typical) | Meaning |
|-----------------|--------|
| `wall_s` | Total run elapsed seconds |
| `batch_wall_s` | One baseline batch elapsed seconds |
| `t_compute_ms` | Time waiting on worker `RUN_BATCH` (per replica) |
| `t_coord_ms` | Coordinator-side round time including barrier + swap I/O |

Use wall time for **cost**. Compare science under a **fixed proposal budget**
(or a declared equal wall budget) so faster machines do not fake “better MCMC.”

For CUDA runs, each worker synchronizes its device before returning `STATUS`.
Thus cumulative `sum(t_coord_ms)/1000` includes completed GPU work, the worker
barrier, and TCP swap/control overhead. Compare GPU PT only against a matched
GPU N-cold allocation with one GPU per replica.

### Proposal budget

Number of Metropolis–Hastings **proposals attempted** (Niya `run(n)` attempts
`n-1` proposals). Fair PT vs baseline comparisons should match total proposals
(or clearly state wall-clock equality instead).

### Proposals per second (`propos/s`)

`proposals / wall_time`. Throughput only — not mixing quality.

### Energy / loss \(E\)

Untempered scalar energy (Niya total loss for the MVP contract). Lower is
often “better” for this loss, but the scientific interest is the **trajectory**
and cold-chain exploration, not a single final number from a toy run.

Reported in STATUS / metrics as `energy` or `E`. Temperature scales the
**accept rule**, not the definition of reported \(E\).

### Time-to-threshold (exploration → descent justification)

**Claim to test:** PT cold (\(T=1\)) reaches a chosen energy level \(E^*\) in
fewer rounds / proposals / wall-seconds than an equal-resource **N-cold**
run (same replica count, exchange OFF).

This is the operationalization of “better exploration” when endpoint \(E\)
is already tied: PT may still *get there sooner* by crossing barriers that
independent cold chains climb slowly.

| Quantity | Definition |
|----------|------------|
| Primary \(E^*\) | Explicit `--threshold`, else median of baseline final replica energies |
| PT hit | First round where cold-label \(E \le E^*\) |
| Baseline-best hit | First round where \(\min_i E_i \le E^*\) |
| Baseline-mean hit | First round where \(\mathrm{mean}_i E_i \le E^*\) |
| Speedup | \((\mathrm{baseline\_hit\_index}+1) / (\mathrm{pt\_hit\_index}+1)\) |
| Wall to hit | Cumulative \(\sum t_{\mathrm{coord\_ms}}/1000\) through the hit round |

**Supported** means speedup vs baseline-best (or, weaker, vs baseline-mean)
clearly \(>1\). Endpoint \(E\) alone can look like a tie while this metric
still favors PT — or the reverse.

Analyzer:
`MCMC_implementation/scripts/analyze_descent_diversity.py`
(`--pt-dir`, `--baseline-dir`, optional `--threshold` / `--thresholds`).

### Local acceptance rate \(a_{\mathrm{local}}\)

Fraction of local proposals accepted in a batch (and optionally cumulative
over the run).

- **Diagnostic** for proposal aggressiveness and tempering.
- Hot chains often show higher \(a_{\mathrm{local}}\) by construction.
- Cold \(a_{\mathrm{local}}\) need **not** rise for PT to help mixing.

### Swap acceptance rate \(a_{\mathrm{swap}}\) (PT only)

`swap_accepts / swap_attempts` for coordinator temperature-exchange proposals.

- Ladder **hygiene** (rule-of-thumb band often cited ~20–40%; not a law).
- `a_swap_by_edge` keys are adjacent **current temperature ranks** (`0-1`,
  `1-2`, …), not persistent worker IDs. Workers are re-sorted by temperature
  before each odd/even exchange phase.
- \(a_{\mathrm{swap}} \approx 1\) on a tiny synthetic usually means energies were
  nearly identical — not proof of scientific gain.

### Temperature \(T\) / cold worker

Each replica’s current temperature. After temperature-exchange swaps, the
**cold** label (\(T=1\)) may move between worker ids. Always report metrics
for the **cold label**, not a fixed worker id, when claiming PT benefits.

### Temperature round trips

A complete endpoint-to-endpoint-to-endpoint traversal by one worker state
(cold→hot→cold or hot→cold→hot). Round trips are stronger evidence of ladder
mixing than cold-edge hops alone: zero round trips means exploration from one
end has not yet returned through the full ladder. The descent analyzer reports
both total round trips and counts by worker.

### Fingerprint

Hash / record of config, seeds, and software identity so a run can be cited
and repeated. Stored with baseline outputs (`fingerprint.json`).

---

## Metric roles by experiment type

| Experiment | Must log | Success looks like |
|------------|----------|-------------------|
| Integration / smoke | Job PASS, optional timings | TCP + process placement works |
| Single-chain Bakari/Stancomb baseline | wall, proposals, \(a_{\mathrm{local}}\), \(E\) trajectory, fingerprint | Reproducible cold reference |
| Dual-cold, exchange off | Same + two workers | Equal-resource non-PT control |
| PT | Above + \(a_{\mathrm{swap}}\), \(T\) map, cold \(E\) | Cold exploration better than equal-resource control at same budget |

---

## Poster / paper discipline

- Put **equal-budget cold vs PT** (and Bakari-path baseline) on the poster.
- Keep early toy synthetic runs labeled **integration only** (e.g. \(a_{\mathrm{local}}=1\) everywhere).
- Do not headline “higher acceptance” as the PT result unless you mean a
  carefully defined cold-chain mixing metric.
