"""Validated, versioned glacier CRF science profiles."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pandas as pd
import yaml

from .stancomb_crf import resolve_data_dir

REQUIRED_COLUMNS = (
    "x", "y", "bed", "dhdt", "smb", "velx", "vely", "bedmap_mask",
    "bedmap_surf", "bedmap_bed", "highvel_mask", "bedmachine_thickness",
)


def load_science_profile(path: str | Path, data_dir: str | Path) -> dict:
    """Load a profile and validate its files, table columns, and numeric knobs."""
    profile_path = Path(path)
    if not profile_path.is_absolute():
        profile_path = (Path(__file__).resolve().parents[2] / profile_path).resolve()
    if not profile_path.is_file():
        raise ValueError(f"science profile missing: {profile_path}")
    profile = yaml.safe_load(profile_path.read_text())
    if not isinstance(profile, dict) or profile.get("schema_version") != 1 or profile.get("builder") != "glacier_crf":
        raise ValueError(f"{profile_path}: expected schema_version: 1 and builder: glacier_crf")
    root = resolve_data_dir(data_dir)
    if not root.is_dir():
        raise ValueError(f"glacier data directory missing: {root}")
    for section, keys in {
        "files": ("gridded_csv", "init_bed"),
        "grid": ("resolution",),
        "loss": ("sigma_mc", "map_func", "mass_conv_in_region"),
        "variogram": ("params",),
        "rand_field": ("range_min", "range_max", "scale_min", "scale_max", "block_min", "block_max", "logistic", "spectral", "update_type"),
        "region": ("use_highvel_mask",),
    }.items():
        values = profile.get(section)
        if not isinstance(values, dict):
            raise ValueError(f"{profile_path}: missing {section} mapping")
        for key in keys:
            if key not in values:
                raise ValueError(f"{profile_path}: missing {section}.{key}")
    for name in ("gridded_csv", "init_bed"):
        value = profile["files"][name]
        if not isinstance(value, str) or not value or Path(value).name != value:
            raise ValueError(f"files.{name} must be a filename inside data_dir")
        if not (root / value).is_file():
            raise ValueError(f"missing files.{name}: {root / value}")
    columns = set(pd.read_csv(root / profile["files"]["gridded_csv"], nrows=0).columns)
    missing = sorted(set(REQUIRED_COLUMNS) - columns)
    if missing:
        raise ValueError(f"{root / profile['files']['gridded_csv']}: missing CSV columns: {missing}")
    for label, value in (
        ("grid.resolution", profile["grid"]["resolution"]),
        ("loss.sigma_mc", profile["loss"]["sigma_mc"]),
        ("rand_field.range_min", profile["rand_field"]["range_min"]),
        ("rand_field.range_max", profile["rand_field"]["range_max"]),
        ("rand_field.scale_min", profile["rand_field"]["scale_min"]),
        ("rand_field.scale_max", profile["rand_field"]["scale_max"]),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{label} must be positive and finite")
    rf = profile["rand_field"]
    if rf["range_min"] > rf["range_max"] or rf["scale_min"] > rf["scale_max"]:
        raise ValueError("rand_field min must not exceed max")
    for key in ("block_min", "block_max"):
        if isinstance(rf[key], bool) or not isinstance(rf[key], int) or rf[key] < 1:
            raise ValueError(f"rand_field.{key} must be a positive integer")
    if rf["block_min"] > rf["block_max"]:
        raise ValueError("rand_field.block_min must not exceed block_max")
    for key in ("L", "x0", "k", "offset"):
        value = rf["logistic"].get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"rand_field.logistic.{key} must be finite")
    params = profile["variogram"]["params"]
    if not isinstance(params, list) or len(params) != 4 or any(
        isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in params
    ) or params[0] <= 0 or params[2] <= 0 or params[3] < 0:
        raise ValueError("variogram.params must be [positive range, sill, positive smoothness, nonnegative nugget]")
    if profile["loss"]["map_func"] != "sumsquare" or rf["update_type"] != "CRF_weight":
        raise ValueError("glacier_crf v1 supports sumsquare loss and CRF_weight updates")
    for label, value in (("loss.mass_conv_in_region", profile["loss"]["mass_conv_in_region"]),
                         ("rand_field.spectral", rf["spectral"]), ("region.use_highvel_mask", profile["region"]["use_highvel_mask"])):
        if not isinstance(value, bool):
            raise ValueError(f"{label} must be boolean")
    return profile


def profile_hash(profile: dict) -> str:
    return hashlib.sha256(json.dumps(profile, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
