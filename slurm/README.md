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

## Ranked-neighbor correctness smoke

Before repeating the long campaign, verify that exchanges remain adjacent in
current temperature rank after labels move between worker IDs:

```bash
sbatch slurm/cpp_ranked_neighbor_smoke.sh
```

This six-replica PT-only gate runs 2,000 rounds (300,000 total proposals),
targets a few minutes of active sampling, and checks every recorded exchange
event. A successful log ends with:

```text
PASS: every exchange proposal used adjacent current temperature ranks
```
