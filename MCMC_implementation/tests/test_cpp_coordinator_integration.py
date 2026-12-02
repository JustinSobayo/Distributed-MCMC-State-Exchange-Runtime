"""Exercise the C++ coordinator with the unchanged synthetic Python workers."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BINARY = ROOT / "cpp_runtime" / "build" / "pt_coordinator"


def test_cpp_coordinator_two_python_replicas(tmp_path: Path) -> None:
    if os.name == "nt":
        pytest.skip("Phase A coordinator is a POSIX executable; run this test on Linux")
    binary = Path(os.environ.get("PT_CPP_BINARY", DEFAULT_BINARY))
    if not binary.is_file():
        pytest.skip("build cpp_runtime/pt_coordinator first")
    config = yaml.safe_load((ROOT / "MCMC_implementation/configs/two_replica_pt_synthetic.yaml").read_text())
    config["sampling"]["rounds"] = 2
    config["sampling"]["batch_n_iterations"] = 3
    config["runtime"]["output_dir"] = str(tmp_path / "pt_results")
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config))
    completed = subprocess.run(
        [sys.executable, str(ROOT / "MCMC_implementation/scripts/run_two_replica_pt.py"),
         "--config", str(config_path), "--cpp-binary", str(binary)],
        cwd=ROOT, capture_output=True, text=True, timeout=180,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    summary = json.loads((tmp_path / "pt_results/summary.json").read_text())
    rounds = json.loads((tmp_path / "pt_results/round_metrics.json").read_text())
    assert summary["rounds"] == len(rounds) == 2
    assert summary["replicas"] == 2
    assert summary["swap_attempts"] == 2
    assert summary["science"]["backend"] == "cpu"
    assert all(len(record["E"]) == 2 for record in rounds)
