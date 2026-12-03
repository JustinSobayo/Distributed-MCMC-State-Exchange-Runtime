# SLURM orchestration

## Net smoke (outbound TCP)

From the **repo root** on Blue:

```bash
mkdir -p /blue/gly4930/justinsobayo/mcmc_runtime/net_smoke
sbatch slurm/net_smoke_same_node.sh
sbatch slurm/net_smoke_two_nodes.sh
```

Logs: `/blue/gly4930/justinsobayo/mcmc_runtime/net_smoke/`. Details: `docs/hipergator_outbound_connect_smoke_test.md`.

## GPU PT

The runtime uses one CUDA device per replica and the C++ TCP coordinator:

```bash
# 2-GPU/r40 correctness and wiring gate
sbatch slurm/gpu_pt_smoke.sh

# after smoke passes: matched 6-GPU/r400 N-cold → PT benchmark
sbatch slurm/gpu_pt_six_replica_benchmark.sh
```

See `docs/gpu_pt.md`. GPU type syntax can be allocation-specific; preserve the
requested count when replacing generic `#SBATCH --gpus=N`.

## Long CPU C++ benchmark

The r7200 pair targets about 30 minutes of active sampling per workflow at the
measured r400 rate and performs 4.32 million proposals per workflow:

```bash
sbatch slurm/cpp_long_wallclock_benchmark.sh
```

It runs matched 6-cold then 6-replica PT in one allocation and writes both the
platform wall metric and time-to-energy analysis under `figures/`.

## Hot, dense CPU PT campaign

The follow-up campaign tests the main tuning hypothesis from the r7200 result:
the `Tmax=1.12` ladder was too mild and exchanged too infrequently. It compares
24 independent cold replicas against 24 PT replicas in one allocation:

- geometric `T=1.0..1.4` ladder with approximately 1.47% adjacent gaps;
- 25 proposals between exchanges instead of 100;
- 720,000 proposals per replica (17.28 million per workflow);
- periodic bed snapshots for exploration-diversity analysis.

```bash
sbatch slurm/cpp_hot_dense_pt_benchmark.sh
```

The job prints every `a_swap_by_edge` value after completion. Treat the ladder
as healthy only if no edge is a severe bottleneck; approximately 0.20-0.40 per
edge is the initial target. A defensible improvement still requires PT to beat
the matched 24-cold control on threshold, mixing, or bed-diversity metrics.
