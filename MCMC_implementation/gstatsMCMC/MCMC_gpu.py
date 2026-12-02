"""Bundled entry point for the tempered PyTorch CRF chain.

The GPU implementation remains in the vendored geostatisticalMCMC source tree,
while runtime users import it from the same bundled ``gstatsMCMC`` package as
the CPU chain. This shim prevents Python package shadowing between both trees.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

_SOURCE = (
    Path(__file__).resolve().parents[1]
    / "geostatisticalMCMC"
    / "gstatsMCMC"
    / "MCMC_gpu.py"
)
_SPEC = importlib.util.spec_from_file_location("_gstatsmcmc_tempered_gpu", _SOURCE)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError(f"cannot load GPU MCMC implementation from {_SOURCE}")
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)

chain_crf_gpu = _MODULE.chain_crf_gpu
get_mass_conservation_residual_tensor = _MODULE.get_mass_conservation_residual_tensor
spectral_synthesis_field_torch = _MODULE.spectral_synthesis_field_torch

__all__ = [
    "chain_crf_gpu",
    "get_mass_conservation_residual_tensor",
    "spectral_synthesis_field_torch",
]
