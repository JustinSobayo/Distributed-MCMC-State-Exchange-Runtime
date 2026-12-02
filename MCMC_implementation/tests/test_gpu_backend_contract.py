"""GPU PT contract tests that do not require a CUDA device."""

from __future__ import annotations

import ast
import inspect
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
IMPL = ROOT / "MCMC_implementation"
if str(IMPL) not in sys.path:
    sys.path.insert(0, str(IMPL))

from workers.pt_config import validate_pt_config  # noqa: E402


GPU_SOURCE = (
    ROOT
    / "MCMC_implementation"
    / "geostatisticalMCMC"
    / "gstatsMCMC"
    / "MCMC_gpu.py"
)


def test_cuda_backend_is_valid_and_gpu_alias_normalizes() -> None:
    cuda = validate_pt_config(
        {"science": {"backend": "cuda"}, "exchange": {"enabled": True}}
    )
    alias = validate_pt_config(
        {"science": {"backend": "gpu"}, "exchange": {"enabled": True}}
    )
    assert cuda["science"]["backend"] == "cuda"
    assert alias["science"]["backend"] == "cuda"


def test_gpu_run_source_has_tempered_adapter_contract() -> None:
    tree = ast.parse(GPU_SOURCE.read_text())
    run = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "run"
    )
    names = {argument.arg for argument in run.args.args}
    assert {"rng_seed", "temperature"} <= names
    source = ast.get_source_segment(GPU_SOURCE.read_text(), run) or ""
    assert "(loss_prev - loss_next) / temperature" in source
    assert "torch.cuda.synchronize" in source


def test_gpu_chain_runs_through_adapter_on_torch_cpu_fallback() -> None:
    pytest.importorskip("torch")
    from adapters.topography_mcmc_adapter import (
        TopographyMCMCAdapter,
        build_synthetic_crf_pair,
    )

    chain, rf = build_synthetic_crf_pair(
        rows=8, cols=8, resolution=500.0, backend="cuda"
    )
    assert {"rng_seed", "temperature"} <= set(inspect.signature(chain.run).parameters)
    adapter = TopographyMCMCAdapter()
    adapter.initialize(chain, rf, rng_seed=7, temperature=2.0)
    result = adapter.run_batch(3)
    assert result["temperature"] == 2.0
    assert result["proposals_this_batch"] == 2
    assert result["energy"] is not None
