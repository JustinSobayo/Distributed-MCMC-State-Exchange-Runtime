from __future__ import annotations

import sys
import subprocess
import json
import types
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adapters.glacier_crf import build_glacier_crf_pair
from adapters.science_profile import load_science_profile, profile_hash
from adapters.topography_mcmc_adapter import TopographyMCMCAdapter
from workers.problem_factory import science_metadata


def fixture_profile(tmp_path):
    profile = yaml.safe_load((ROOT / "configs/profiles/science_profile_template.yaml").read_text())
    profile["files"] = {"gridded_csv": "grid.csv", "init_bed": "bed.txt"}
    profile["grid"]["resolution"] = 500.0
    profile["rand_field"].update(range_min=2000.0, range_max=6000.0,
                                  scale_min=5.0, scale_max=15.0, block_min=3, block_max=7)
    profile["variogram"]["params"] = [2000.0, 2.0, 3.0, 0.0]
    rows = []
    for y in range(8):
        for x in range(8):
            rows.append(dict(x=x * 500, y=y * 500, bed=-200.0, dhdt=0.0, smb=0.3,
                             velx=20.0, vely=5.0, bedmap_mask=1, bedmap_surf=200.0,
                             bedmap_bed=-200.0, highvel_mask=1, bedmachine_thickness=400.0))
    pd.DataFrame(rows).to_csv(tmp_path / "grid.csv", index=False)
    np.savetxt(tmp_path / "bed.txt", np.full((8, 8), -200.0))
    path = tmp_path / "profile.yaml"
    path.write_text(yaml.safe_dump(profile))
    return path


def test_glacier_profile_build_and_batch(tmp_path):
    path = fixture_profile(tmp_path)
    profile = load_science_profile(path, tmp_path)
    chain, rf = build_glacier_crf_pair(data_dir=tmp_path, science_config=path)
    metadata = science_metadata("glacier_crf", chain, data_dir=tmp_path,
                                sigma_mc=999.0, science_config=path)
    assert metadata["profile_hash"] == profile_hash(profile)
    assert metadata["sigma_mc"] == profile["loss"]["sigma_mc"]
    adapter = TopographyMCMCAdapter()
    adapter.initialize(chain, rf, rng_seed=0, temperature=1.0)
    assert np.isfinite(adapter.run_batch(3)["energy"])


def test_missing_csv_column_is_named(tmp_path):
    path = fixture_profile(tmp_path)
    frame = pd.read_csv(tmp_path / "grid.csv").drop(columns=["velx"])
    frame.to_csv(tmp_path / "grid.csv", index=False)
    with pytest.raises(ValueError, match="velx"):
        load_science_profile(path, tmp_path)


def test_stock_run_without_temperature_fails_at_initialize(tmp_path):
    path = fixture_profile(tmp_path)
    chain, rf = build_glacier_crf_pair(data_dir=tmp_path, science_config=path)
    chain.run = types.MethodType(lambda self, n_iter, RF: None, chain)
    with pytest.raises(RuntimeError, match="bundled tempered"):
        TopographyMCMCAdapter().initialize(chain, rf)


def test_glacier_profile_two_worker_launcher(tmp_path):
    profile_path = fixture_profile(tmp_path)
    config = yaml.safe_load((ROOT / "configs/two_replica_pt_synthetic.yaml").read_text())
    config["science"].update(problem="glacier_crf", data_dir=str(tmp_path), config=str(profile_path))
    config["sampling"].update(rounds=1, batch_n_iterations=3)
    config["runtime"]["output_dir"] = str(tmp_path / "results")
    config["logging"]["save_beds"] = True
    run_path = tmp_path / "run.yaml"
    run_path.write_text(yaml.safe_dump(config))
    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts/run_two_replica_pt.py"), "--config", str(run_path)],
        cwd=ROOT.parent, capture_output=True, text=True, timeout=90,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    summary = json.loads((tmp_path / "results/summary.json").read_text())
    assert summary["replicas"] == 2 and summary["science"]["problem"] == "glacier_crf"
    assert (tmp_path / "results/beds/cold_bed.npy").is_file()
