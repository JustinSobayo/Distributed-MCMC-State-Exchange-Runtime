# Documentation

The scientific implementation is maintained separately under
`MCMC_implementation/geostatisticalMCMC/` and is treated as an unchanged
external workload. The runtime integrates through a minimal adapter interface
rather than requiring a rewrite of Niya's MCMC loop.

Project integration is organized as:

- `MCMC_implementation/adapters/` — Python wrapper (`run_batch`, energy, temperature, checkpoint)
- `MCMC_implementation/workers/` — per-replica entry point
- `cpp_runtime/` — C++/TCP PT coordinator (MVP: temperature exchange)
- `cpp_state_communication_implementation_plan.md` — **agent handoff** to implement C++ coordinator + optional state blobs
- `poster_visualization_compilation_plan.md` — which figures to paste on Justin’s poster (dead vs dense ladder pair)
- `../scripts/setup_local.sh` / `setup_local.ps1` — fast clone → env → synthetic smoke
- `apptainer.md` — Apptainer image build/run (YAML-only researcher path)
- `glacier_science_profile_and_niya_compat_plan.md` — any-glacier science profiles + Niya `temperature` / stock-MCMC compatibility
- `../containers/mcmc_pt.def` — Apptainer definition (`scripts/apptainer_*.sh`)
- `slurm/` — HiPerGator / SLURM orchestration

Project notes and plans live in this folder:

- `benchmark_metrics.md` — glossary of wall time, \(E\), \(a_{\mathrm{local}}\), \(a_{\mathrm{swap}}\), fingerprint (what we track and why)
- `../benchmarks/README.md` — dated **run archives** only (not the Python harness under `MCMC_implementation/benchmarks/`)
- `../figures/README.md` — Justin’s generated viz outputs (Bakari PNGs stay in `MCMC_implementation/figures/`)
- `stancomb_single_chain_visualization_plan.md` — plot energy/accept from local Stancomb single-chain archive
- `stancomb_two_replica_pt_enablement_plan.md` — why Stancomb PT is blocked + how to wire dual-cold/PT
- `benchmark_figures_implementation_plan.md` — later PT vs dual-cold energy-trace figures
- `single_chain_baseline.md` — runnable cold baseline harness (synthetic + stancomb), metrics, fingerprints
- `python_pt_coordinator.md` — Python two-replica PT loop (swap math, launcher, metrics)
- `parallel_tempering_implementation_plan.md` — locked PT engineering decisions and build order
- `notes.md` — working notes / Stancomb orientation
- `specification.md` — full implementation plan
- `pt_temperature_energy_investigation.md` — PT temperature vs accept rule
- `replica_worker_implementation_plan.md` — asyncio Python worker (**workers connect outbound**) + agent handoff context
- `hipergator_outbound_connect_smoke_test.md` — short SLURM TCP proof (coordinator listens, worker dials) before full worker work
- `hipergator_class_access.md` — SSH, compute/dev sessions, Blue paths, and how to `cd` to your class folder
