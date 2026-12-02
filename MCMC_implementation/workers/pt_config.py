"""YAML configuration loading and validation for the C++ PT runtime."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import yaml

_ALLOWED_PAIRINGS = frozenset({"two_replica", "neighbor_odd_even"})


def _resolve_data_dir(path: str | Path):
    from adapters.stancomb_crf import resolve_data_dir

    return resolve_data_dir(path)


def load_pt_config(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    config = yaml.safe_load(raw)
    if not isinstance(config, dict):
        raise ValueError("configuration must be a YAML mapping")
    return validate_pt_config(config), raw


def validate_pt_config(config: dict[str, Any]) -> dict[str, Any]:
    defaults = {
        "experiment": {"name": "n_replica_pt", "seed": 1234},
        "science": {
            "problem": "synthetic",
            "backend": "cpu",
            "config": None,
            "data_dir": "MCMC_implementation/data",
            "sigma_mc": 3.0,
            "rows": 24,
            "cols": 24,
            "resolution": 500.0,
        },
        "sampling": {
            "replicas": 2,
            "temperatures": [1.0, 2.0],
            "batch_n_iterations": 11,
            "rounds": 5,
            "warmup_rounds": 0,
        },
        "exchange": {"enabled": True, "pairing": "neighbor_odd_even"},
        "logging": {
            "terminal": True,
            "log_every_rounds": 1,
            "save_beds": True,
            "save_beds_every_rounds": 0,
        },
        "runtime": {
            "coordinator_host": "127.0.0.1",
            "coordinator_port": 5000,
            "round_timeout_seconds": 600,
            "register_timeout_seconds": 1800,
            "output_dir": "results/n_replica_pt_synthetic",
        },
    }
    unknown = set(config) - set(defaults)
    if unknown:
        raise ValueError(f"unknown configuration sections: {sorted(unknown)}")
    resolved: dict[str, Any] = {}
    for section, values in defaults.items():
        supplied = config.get(section, {})
        if not isinstance(supplied, dict):
            raise ValueError(f"{section} must be a mapping")
        extra = {"rng_seed", "rf_seed", "coordinator_seed"} if section == "experiment" else set()
        if set(supplied) - set(values) - extra:
            raise ValueError(
                f"unknown {section} settings: {sorted(set(supplied) - set(values) - extra)}"
            )
        resolved[section] = {**values, **supplied}

    exp = resolved["experiment"]
    science = resolved["science"]
    sampling = resolved["sampling"]
    exchange = resolved["exchange"]
    logging = resolved["logging"]
    runtime = resolved["runtime"]

    seed = _int(exp["seed"], "experiment.seed")
    exp["rng_seed"] = _int(exp.get("rng_seed", seed), "experiment.rng_seed")
    exp["rf_seed"] = _int(exp.get("rf_seed", seed + 1), "experiment.rf_seed")
    exp["coordinator_seed"] = _int(
        exp.get("coordinator_seed", seed + 99), "experiment.coordinator_seed"
    )
    if not isinstance(exp["name"], str) or not exp["name"].strip():
        raise ValueError("experiment.name must be a nonempty string")

    if science["backend"] == "gpu":
        science["backend"] = "cuda"
    if science["backend"] not in ("cpu", "cuda"):
        raise ValueError("science.backend must be cpu or cuda")
    if science["problem"] not in ("synthetic", "stancomb", "glacier_crf"):
        raise ValueError("science.problem must be synthetic, stancomb, or glacier_crf")
    if not isinstance(science["data_dir"], str) or not science["data_dir"].strip():
        raise ValueError("science.data_dir must be a nonempty path")
    if science["problem"] == "glacier_crf":
        from adapters.science_profile import load_science_profile

        if not isinstance(science["config"], str) or not science["config"].strip():
            raise ValueError("science.config is required for glacier_crf")
        profile = load_science_profile(science["config"], science["data_dir"])
        science["sigma_mc"] = float(profile["loss"]["sigma_mc"])
    elif science["config"] is not None:
        raise ValueError("science.config must be null for synthetic/stancomb")
    sigma_mc = science["sigma_mc"]
    if (
        isinstance(sigma_mc, bool)
        or not isinstance(sigma_mc, (int, float))
        or not math.isfinite(sigma_mc)
        or sigma_mc <= 0
    ):
        raise ValueError("science.sigma_mc must be a positive finite number")
    science["sigma_mc"] = float(sigma_mc)
    if science["problem"] == "synthetic":
        for axis in ("rows", "cols"):
            _int(science[axis], f"science.{axis}", 8)
        resolution = science["resolution"]
        if (
            isinstance(resolution, bool)
            or not isinstance(resolution, (int, float))
            or not math.isfinite(resolution)
            or resolution <= 0
        ):
            raise ValueError("science.resolution must be positive and finite")
    elif science["problem"] == "stancomb":
        data_root = _resolve_data_dir(science["data_dir"])
        if not data_root.is_dir():
            raise ValueError(f"science.data_dir is not a directory: {data_root}")
        for filename in ("StancombWillsDataGridded.csv", "sgs_bed.txt"):
            if not (data_root / filename).is_file():
                raise ValueError(f"Stancomb {filename} missing under data_dir: {data_root / filename}")
        science["data_dir"] = str(data_root)
    else:
        science["data_dir"] = str(_resolve_data_dir(science["data_dir"]))

    replicas = _int(sampling["replicas"], "sampling.replicas", 2)
    temps = sampling["temperatures"]
    if not isinstance(temps, list) or len(temps) != replicas:
        raise ValueError(
            f"sampling.temperatures must be a list of length sampling.replicas ({replicas})"
        )
    temps_f: list[float] = []
    for i, temperature in enumerate(temps):
        if (
            isinstance(temperature, bool)
            or not isinstance(temperature, (int, float))
            or not math.isfinite(temperature)
            or temperature <= 0
        ):
            raise ValueError(f"sampling.temperatures[{i}] must be a positive finite number")
        temps_f.append(float(temperature))
    sampling["temperatures"] = temps_f
    if exchange["enabled"] and temps_f.count(1.0) != 1:
        raise ValueError("PT mode requires exactly one temperature equal to 1.0")
    _int(sampling["batch_n_iterations"], "sampling.batch_n_iterations", 2)
    _int(sampling["rounds"], "sampling.rounds", 1)
    _int(sampling["warmup_rounds"], "sampling.warmup_rounds", 0)
    if sampling["warmup_rounds"] > sampling["rounds"]:
        raise ValueError("sampling.warmup_rounds cannot exceed sampling.rounds")

    if not isinstance(exchange["enabled"], bool):
        raise ValueError("exchange.enabled must be a boolean")
    if exchange["pairing"] not in _ALLOWED_PAIRINGS:
        raise ValueError(
            "exchange.pairing must be one of: " + ", ".join(sorted(_ALLOWED_PAIRINGS))
        )
    if exchange["pairing"] == "two_replica" and replicas != 2:
        raise ValueError("exchange.pairing two_replica requires sampling.replicas == 2")

    if not isinstance(logging["terminal"], bool):
        raise ValueError("logging.terminal must be a boolean")
    if not isinstance(logging["save_beds"], bool):
        raise ValueError("logging.save_beds must be a boolean")
    _int(logging["log_every_rounds"], "logging.log_every_rounds", 1)
    _int(logging["save_beds_every_rounds"], "logging.save_beds_every_rounds", 0)

    if not isinstance(runtime["coordinator_host"], str) or not runtime["coordinator_host"].strip():
        raise ValueError("runtime.coordinator_host must be a nonempty string")
    port = _int(runtime["coordinator_port"], "runtime.coordinator_port", 0)
    if port > 65535:
        raise ValueError("runtime.coordinator_port must be <= 65535")
    for key in ("round_timeout_seconds", "register_timeout_seconds"):
        value = runtime[key]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
        ):
            raise ValueError(f"runtime.{key} must be positive")
    if not isinstance(runtime["output_dir"], str) or not runtime["output_dir"].strip():
        raise ValueError("runtime.output_dir must be a nonempty path")
    return resolved


def _int(value: Any, label: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{label} must be an integer >= {minimum}")
    return value
