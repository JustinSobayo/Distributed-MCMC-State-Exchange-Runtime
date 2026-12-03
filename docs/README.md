# Documentation

User-facing documentation for the distributed MCMC state-exchange runtime:

- [`glacier_science_profile.md`](glacier_science_profile.md) — prepare a
  TopographyMCMC-style glacier dataset and science profile.
- [`cpp_runtime.md`](cpp_runtime.md) — build and run the C++17 TCP coordinator.
- [`gpu_pt.md`](gpu_pt.md) — run matched CUDA parallel-tempering experiments.
- [`single_chain_baseline.md`](single_chain_baseline.md) — establish a
  reproducible cold-chain baseline.
- [`benchmark_metrics.md`](benchmark_metrics.md) — interpret wall time,
  proposal budgets, energy thresholds, swap rates, and round trips.
- [`apptainer.md`](apptainer.md) — build and run the optional container.

Start with the repository [`README`](../README.md) for installation, the
synthetic smoke test, Stancomb usage, custom-glacier configuration, and Slurm
examples.

The runtime source is organized as:

- `MCMC_implementation/adapters/` — scientific sampler adapters.
- `MCMC_implementation/workers/` — process-isolated replica workers.
- `MCMC_implementation/gstatsMCMC/` — the live temperature-aware science code.
- `cpp_runtime/` — the C++ coordinator and framed JSON protocol.
- `slurm/` — CPU and GPU batch scripts.
