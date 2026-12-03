# Apptainer (researcher-facing runtime)

Goal: researchers edit **YAML** and run one command — no conda path hunting.

The image holds scientific Python deps (`MCMC_implementation/environment.yml`).  
**Repo code is bind-mounted**, not baked into the `.sif`, so `git pull` / YAML edits do not require a rebuild.

The bind mount includes the bundled tempered `MCMC_implementation/gstatsMCMC` package. PT requires its `chain_crf.run(temperature=...)` interface; a stock Niya copy without it is unsupported. Keep the repo package first on `PYTHONPATH` inside the container.

## Build once (HPG compute node)

```bash
cd /blue/gly4930/<user>/mcmc_runtime/Distributed-MCMC-State-Exchange-Runtime
module load apptainer   # name may vary on HPG
srun --account=gly4930 --qos=gly4930 -c 4 --mem=16gb -t 2:00:00 --pty bash -i
bash scripts/apptainer_build.sh
```

Produces `containers/mcmc_pt.sif` (large; keep on `/blue`). First build can take **20–60+ minutes**.

If `--fakeroot` fails at your site:

```bash
APPTAINER_NO_FAKEROOT=1 bash scripts/apptainer_build.sh
# or follow your cluster documentation for remote/privileged builds
```

## Run (YAML only)

```bash
module load apptainer
bash scripts/apptainer_run_pt.sh MCMC_implementation/configs/two_replica_pt_synthetic.yaml

# Stancomb ladder examples
bash scripts/apptainer_run_pt.sh MCMC_implementation/configs/four_replica_stancomb_pt.yaml
bash scripts/apptainer_run_pt.sh MCMC_implementation/configs/four_replica_stancomb_pt_T1.35.yaml
```

C++ coordinator is the launcher default (binary built on the host; bind-mounted with the repo):

```bash
bash scripts/apptainer_run_pt.sh MCMC_implementation/configs/two_replica_pt_synthetic.yaml
```

## What researchers change

| Change | Rebuild `.sif`? |
|--------|-----------------|
| YAML temps / rounds / `output_dir` / `save_beds` | No |
| Python worker / coordinator code (`git pull`) | No |
| `environment.yml` / new pip deps | **Yes** |

## Notes

- Still use a **compute** node for Stancomb PT (not login).
- Results land in the YAML `runtime.output_dir` on the host filesystem.
- Apptainer does not replace the YAML launcher — it wraps it with fixed deps.
