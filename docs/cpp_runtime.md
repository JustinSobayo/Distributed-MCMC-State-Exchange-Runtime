# C++ PT coordinator (Phase A)

The coordinator is a C++17 TCP control plane. Python replica workers still own the scientific chains and dial out to it. The wire format is the existing four-byte big-endian length plus UTF-8 JSON object. It exchanges temperature assignments; it does not transfer beds or checkpoints.

Build on Linux (including HiPerGator) with CMake 3.20+ and a C++17 compiler. CMake uses an installed nlohmann/json package when available; otherwise it fetches 3.11.3 during configuration.

```bash
cmake -S cpp_runtime -B cpp_runtime/build -DCMAKE_BUILD_TYPE=Release
cmake --build cpp_runtime/build -j
ctest --test-dir cpp_runtime/build --output-on-failure
```

Run the launcher in the configured Python science environment (C++ coordinator is the default):

```bash
python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/two_replica_pt_synthetic.yaml
```

Use `--coordinator python` only for debugging. Use `--cpp-binary PATH` if the executable is elsewhere. The C++ executable also runs directly (`--help` lists flags); it prints `PT_COORDINATOR_PORT=<port>` after binding. Results go to the configured `runtime.output_dir` as `summary.json` and `round_metrics.json`. With `--save-beds` (default; launcher passes `logging.save_beds`), it asks each Python worker to write `beds/replica_<id>_bed.npy` and `beds/cold_bed.npy` before `SHUTDOWN` (beds stay on disk — not transferred over TCP). Set `logging.save_beds_every_rounds: N` (passed as `--save-beds-every-rounds`) to also dump cold (PT) or all-replica (multi-cold) beds under `beds/snapshots/` every N rounds for descent/diversity analysis.

The C++ coordinator uses `std::mt19937_64`; Python uses NumPy's default RNG. Identical seeds do not imply identical swap draws, so compare round counts, frame compatibility, metrics structure, and valid swap rates rather than individual decisions. Phase B state blob exchange remains unimplemented.

The protocol and coordinator tests passed in a Linux container. Two actual synthetic workers from the `gstatsMCMC` conda environment also completed two rounds against the Linux C++ coordinator over localhost TCP; the resulting summary reported two swap attempts and two accepted swaps. The automated science integration test is in `MCMC_implementation/tests/test_cpp_coordinator_integration.py` and should be run in a Linux science environment after building. The default host Python lacks `gstatsim`; the conda Python was used for the manual integration run.
