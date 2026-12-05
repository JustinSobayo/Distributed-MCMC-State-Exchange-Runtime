#!/usr/bin/env bash
#SBATCH --job-name=junia-runtime
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --time=00:15:00
#SBATCH --output=slurm-%j.out
set -euo pipefail
: "${RUNTIME_DIR:?Set the runtime checkout directory}"
: "${SCIENCE_PYTHON:?Set the scientific environment python executable}"
: "${CONFIG_FILE:?Set an absolute path to a cluster-compatible YAML config}"
: "${OUTPUT_DIR:?Set a writable output directory}"
MODE="${MODE:-mcmc}"
mkdir -p "$OUTPUT_DIR"
cd "$RUNTIME_DIR"
if [[ "$MODE" == "mcmc" ]]; then
    "$SCIENCE_PYTHON" MCMC_implementation/scripts/run_single_chain_baseline.py --config "$CONFIG_FILE" --output-dir "$OUTPUT_DIR"
elif [[ "$MODE" == "pt" ]]; then
    # PT YAML runtime.output_dir must already equal OUTPUT_DIR.
    "$SCIENCE_PYTHON" MCMC_implementation/scripts/run_two_replica_pt.py --config "$CONFIG_FILE"
else
    echo "MODE must be mcmc or pt" >&2
    exit 2
fi
