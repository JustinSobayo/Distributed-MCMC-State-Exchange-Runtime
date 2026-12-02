# GPU parallel tempering through the C++ runtime

GPU PT uses the same YAML and wire protocol as CPU PT:

- C++17 coordinator: barriers, neighbor swaps, temperature assignments, metrics.
- One Python worker per replica: PyTorch/CUDA geostatistical MCMC science.
- One visible GPU per replica for fair parallel timing.
- Beds remain on each worker; only JSON control/status frames cross TCP.

## Environment

Build the coordinator and use a Python environment with the project science
dependencies plus a CUDA-compatible PyTorch:

```bash
cmake -S cpp_runtime -B cpp_runtime/build -DCMAKE_BUILD_TYPE=Release
cmake --build cpp_runtime/build -j
python -c "import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name())"
```

The canonical YAML switch is:

```yaml
science:
  backend: cuda
```

`gpu` is accepted as an alias and normalized to `cuda`. The launcher requires
`CUDA_VISIBLE_DEVICES` to contain at least as many devices as
`sampling.replicas`, then pins worker `i` to visible device `i`. It fails rather
than silently time-sharing devices.

## HiPerGator

Start with the matched two-GPU smoke:

```bash
mkdir -p /blue/gly4930/justinsobayo/mcmc_runtime/campaign_logs
sbatch slurm/gpu_pt_smoke.sh
```

After that passes, submit the matched six-GPU r400 benchmark:

```bash
sbatch slurm/gpu_pt_six_replica_benchmark.sh
```

HiPerGator GPU resource names can vary by partition/account. If generic
`#SBATCH --gpus=N` is rejected, change only that directive to the GPU type made
available to the allocation; do not reduce the GPU count while keeping N
replicas for a platform claim.

Outputs:

- `results/*_cuda*` — summaries and round metrics
- `figures/platform_wallclock_*_cuda.json` — exact matched wall reduction
- `figures/time_to_threshold_*_cuda.{json,png}` — scientific descent comparison

## Fair claims

Compare GPU PT only with the matched GPU N-cold control: same devices, rounds,
proposals, data, and seeds, run back-to-back in one allocation. CPU and GPU
results are separate experiments.

`t_coord_ms` includes the worker barrier, TCP control/swaps, and synchronized
GPU batch completion. Summing it over rounds gives coordinator-observed
end-to-end experiment wall time. Faster GPU execution is a platform result;
better cold-chain time-to-energy, ESS, mode coverage, or round trips is a
separate scientific result.
