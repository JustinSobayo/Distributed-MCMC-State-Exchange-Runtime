"""Integration smoke for the two-replica Python PT launcher."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml
import pytest

_ROOT = Path(__file__).resolve().parents[1]
_REPO = _ROOT.parent
_CPP_BINARY = _REPO / "cpp_runtime" / "build" / "pt_coordinator"


def test_two_replica_pt_launcher_smoke():
    if not _CPP_BINARY.is_file():
        pytest.skip("build the C++ coordinator first")
    with tempfile.TemporaryDirectory(prefix="pt_smoke_") as tmp:
        output_dir = Path(tmp) / "out"
        config = {
            "experiment": {
                "name": "pt_smoke",
                "seed": 7,
                "rng_seed": 7,
                "rf_seed": 8,
                "coordinator_seed": 9,
            },
            "science": {
                "problem": "synthetic",
                "backend": "cpu",
                "config": None,
                "rows": 24,
                "cols": 24,
                "resolution": 500.0,
            },
            "sampling": {
                "replicas": 2,
                "temperatures": [1.0, 2.0],
                "batch_n_iterations": 3,
                "rounds": 2,
                "warmup_rounds": 0,
            },
            "exchange": {"enabled": True, "pairing": "two_replica"},
            "logging": {"terminal": False, "log_every_rounds": 1},
            "runtime": {
                "coordinator_host": "127.0.0.1",
                "coordinator_port": 0,
                "round_timeout_seconds": 120,
                "output_dir": str(output_dir),
            },
        }
        config_path = Path(tmp) / "pt_smoke.yaml"
        config_path.write_text(yaml.safe_dump(config, sort_keys=False))

        proc = subprocess.run(
            [
                sys.executable,
                str(_ROOT / "scripts" / "run_two_replica_pt.py"),
                "--config",
                str(config_path),
                "--cpp-binary",
                str(_CPP_BINARY),
            ],
            cwd=str(_ROOT),
            capture_output=True,
            text=True,
            timeout=180,
        )
        if proc.returncode != 0:
            raise AssertionError(
                f"launcher failed ({proc.returncode})\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
            )

        summary = json.loads((output_dir / "summary.json").read_text())
        assert summary["rounds"] == 2
        assert summary["exchange_enabled"] is True
        assert summary["swap_attempts"] == 2
        assert 0 <= summary["swap_accepts"] <= 2
        rounds = json.loads((output_dir / "round_metrics.json").read_text())
        assert len(rounds) == 2
        assert all(len(row["E"]) == 2 for row in rounds)
        assert all(row["cold_worker"] in (0, 1) for row in rounds)


def test_validate_cold_baseline_allows_two_ones():
    sys.path.insert(0, str(_ROOT))
    from workers.pt_config import validate_pt_config

    config = validate_pt_config(
        {
            "sampling": {"temperatures": [1.0, 1.0], "rounds": 1, "batch_n_iterations": 3},
            "exchange": {"enabled": False},
        }
    )
    assert config["exchange"]["enabled"] is False
    assert config["sampling"]["temperatures"] == [1.0, 1.0]


def test_neighbor_pairs_odd_even():
    sys.path.insert(0, str(_ROOT))
    from workers.pairing import neighbor_pairs, pairs_for_config

    assert neighbor_pairs(2, 0) == [(0, 1)]
    assert neighbor_pairs(2, 1) == [(0, 1)]
    assert neighbor_pairs(4, 0) == [(0, 1), (2, 3)]
    assert neighbor_pairs(4, 1) == [(1, 2)]
    assert pairs_for_config("two_replica", 2, 5) == [(0, 1)]
    assert pairs_for_config("neighbor_odd_even", 4, 0) == [(0, 1), (2, 3)]


def test_validate_four_replica_pt_config():
    sys.path.insert(0, str(_ROOT))
    from workers.pt_config import validate_pt_config

    config = validate_pt_config(
        {
            "sampling": {
                "replicas": 4,
                "temperatures": [1.0, 1.02, 1.05, 1.10],
                "rounds": 1,
                "batch_n_iterations": 3,
            },
            "exchange": {"enabled": True, "pairing": "neighbor_odd_even"},
        }
    )
    assert config["sampling"]["replicas"] == 4
    assert config["exchange"]["pairing"] == "neighbor_odd_even"


def test_four_replica_pt_launcher_smoke():
    if not _CPP_BINARY.is_file():
        pytest.skip("build the C++ coordinator first")
    with tempfile.TemporaryDirectory(prefix="pt4_smoke_") as tmp:
        output_dir = Path(tmp) / "out"
        config = {
            "experiment": {
                "name": "pt4_smoke",
                "seed": 11,
                "rng_seed": 11,
                "rf_seed": 12,
                "coordinator_seed": 13,
            },
            "science": {
                "problem": "synthetic",
                "backend": "cpu",
                "config": None,
                "rows": 24,
                "cols": 24,
                "resolution": 500.0,
            },
            "sampling": {
                "replicas": 4,
                "temperatures": [1.0, 1.02, 1.05, 1.10],
                "batch_n_iterations": 3,
                "rounds": 2,
                "warmup_rounds": 0,
            },
            "exchange": {"enabled": True, "pairing": "neighbor_odd_even"},
            "logging": {"terminal": False, "log_every_rounds": 1},
            "runtime": {
                "coordinator_host": "127.0.0.1",
                "coordinator_port": 0,
                "round_timeout_seconds": 120,
                "output_dir": str(output_dir),
            },
        }
        config_path = Path(tmp) / "pt4_smoke.yaml"
        config_path.write_text(yaml.safe_dump(config, sort_keys=False))

        proc = subprocess.run(
            [
                sys.executable,
                str(_ROOT / "scripts" / "run_two_replica_pt.py"),
                "--config",
                str(config_path),
                "--cpp-binary",
                str(_CPP_BINARY),
            ],
            cwd=str(_ROOT),
            capture_output=True,
            text=True,
            timeout=180,
        )
        if proc.returncode != 0:
            raise AssertionError(
                f"launcher failed ({proc.returncode})\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
            )

        summary = json.loads((output_dir / "summary.json").read_text())
        assert summary["replicas"] == 4
        assert summary["exchange_pairing"] == "neighbor_odd_even"
        assert summary["swap_attempts"] >= 2  # even round: 2 pairs; odd: 1 pair
        rounds = json.loads((output_dir / "round_metrics.json").read_text())
        assert len(rounds) == 2
        assert all(len(row["E"]) == 4 for row in rounds)
        assert all(isinstance(row.get("swaps"), list) for row in rounds)
        assert "0-1" in summary["swap_attempts_by_edge"]
