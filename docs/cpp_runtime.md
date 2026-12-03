# C++ PT coordinator (Phase A)

The coordinator is the sole supported C++17 TCP control plane. Python replica
workers own the CPU or CUDA scientific chains and dial out to it. The wire
format is four-byte big-endian length plus UTF-8 JSON. It exchanges temperature
assignments; it does not transfer beds or checkpoints.

For `neighbor_odd_even`, workers are sorted by their current temperature before
every exchange phase. Pairing alternates over adjacent temperature ranks, so
temperature labels remain on a canonical neighboring ladder even after they
move to non-neighboring worker IDs. Swap records contain worker IDs, rank IDs,
pre-swap temperatures, and a stable rank-edge key used by
`a_swap_by_edge`.

Build on Linux (including HiPerGator) with CMake 3.20+ and a C++17 compiler. CMake uses an installed nlohmann/json package when available; otherwise it fetches 3.11.3 during configuration.

```bash
cmake -S cpp_runtime -B cpp_runtime/build -DCMAKE_BUILD_TYPE=Release
cmake --build cpp_runtime/build -j
ctest --test-dir cpp_runtime/build --output-on-failure
```

Run the launcher in the configured Python science environment:

```bash
python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/two_replica_pt_synthetic.yaml
```

Use `--cpp-binary PATH` if the executable is elsewhere. The C++ executable also
runs directly (`--help` lists flags); it prints `PT_COORDINATOR_PORT=<port>`
after binding. Results go to `runtime.output_dir` as `summary.json` and
`round_metrics.json`. With `--save-beds` (default; launcher passes
`logging.save_beds`), it asks each Python worker to write
`beds/replica_<id>_bed.npy` and `beds/cold_bed.npy` before `SHUTDOWN` (beds stay
on disk — not transferred over TCP). Set `logging.save_beds_every_rounds: N`
to also dump cold (PT) or all-replica beds periodically.

Configuration loading/validation lives in `workers/pt_config.py`; there is no
Python coordinator fallback.

The C++ coordinator uses `std::mt19937_64`; Python uses NumPy's default RNG. Identical seeds do not imply identical swap draws, so compare round counts, frame compatibility, metrics structure, and valid swap rates rather than individual decisions. Phase B state blob exchange remains unimplemented.

The protocol and coordinator tests passed in a Linux container. Two actual synthetic workers from the `gstatsMCMC` conda environment also completed two rounds against the Linux C++ coordinator over localhost TCP; the resulting summary reported two swap attempts and two accepted swaps. The automated science integration test is in `MCMC_implementation/tests/test_cpp_coordinator_integration.py` and should be run in a Linux science environment after building. The default host Python lacks `gstatsim`; the conda Python was used for the manual integration run.
