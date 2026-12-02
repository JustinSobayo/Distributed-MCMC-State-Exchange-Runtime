"""Build a T3-style CRF chain from gridded glacier data and a science profile."""

from __future__ import annotations

import numpy as np
import pandas as pd

from gstatsMCMC import MCMC

from .science_profile import load_science_profile
from .stancomb_crf import resolve_data_dir


def build_glacier_crf_pair(
    *, data_dir, science_config, rf_seed=1, chain_seed=0, backend="cpu"
):
    profile = load_science_profile(science_config, data_dir)
    root = resolve_data_dir(data_dir)
    frame = pd.read_csv(root / profile["files"]["gridded_csv"])
    x, y = np.sort(frame.x.unique()), np.sort(frame.y.unique())
    shape = (len(y), len(x))
    if len(frame) != shape[0] * shape[1] or frame.duplicated(["x", "y"]).any():
        raise ValueError("gridded CSV must contain exactly one row for every x/y grid cell")
    frame = frame.sort_values(["y", "x"])
    xx, yy = np.meshgrid(x, y)
    def grid(name):
        values = frame[name].to_numpy(dtype=float).reshape(shape)
        return values
    resolution = float(profile["grid"]["resolution"])
    if not (np.allclose(np.diff(x), resolution) and np.allclose(np.diff(y), resolution)):
        raise ValueError("CSV x/y spacing does not match grid.resolution")
    initial_bed = np.loadtxt(root / profile["files"]["init_bed"])
    if initial_bed.shape != shape or not np.isfinite(initial_bed).all():
        raise ValueError(f"init bed must be a finite array with grid shape {shape}; got {initial_bed.shape}")
    mask = grid("bedmap_mask") == 1
    surface = grid("bedmap_surf")
    initial_bed = np.where((surface - initial_bed <= 0) & mask, surface - 1, initial_bed)
    cond_bed = np.where(mask, grid("bed"), grid("bedmap_bed"))
    region = grid("highvel_mask") if profile["region"]["use_highvel_mask"] else np.ones(shape)
    chain_class = MCMC.chain_crf
    if backend == "cuda":
        from gstatsMCMC.MCMC_gpu import chain_crf_gpu

        chain_class = chain_crf_gpu
    chain = chain_class(xx, yy, initial_bed, surface, grid("velx"), grid("vely"),
                        grid("dhdt"), grid("smb"), cond_bed, ~np.isnan(cond_bed), mask, resolution)
    chain.set_update_region(bool(profile["region"]["use_highvel_mask"]), region)
    loss = profile["loss"]
    chain.set_loss_type(map_func=loss["map_func"], sigma_mc=float(loss["sigma_mc"]),
                        massConvInRegion=loss["mass_conv_in_region"])
    rf_config = profile["rand_field"]
    variogram = profile["variogram"]["params"]
    rf = MCMC.RandField(range_min_x=rf_config["range_min"], range_max_x=rf_config["range_max"],
                        range_min_y=rf_config["range_min"], range_max_y=rf_config["range_max"],
                        scale_min=rf_config["scale_min"], scale_max=rf_config["scale_max"],
                        nugget_max=variogram[3], model_name="Matern", isotropic=True,
                        smoothness=variogram[2], rng_seed=rf_seed)
    rf.set_block_sizes(rf_config["block_min"], rf_config["block_max"],
                       rf_config["block_min"], rf_config["block_max"])
    logistic = rf_config["logistic"]
    rf.set_weight_param(logis_func_L=logistic["L"], logis_func_x0=logistic["x0"],
                        logis_func_k=logistic["k"], logis_func_offset=logistic["offset"],
                        max_dist=variogram[0], resolution=resolution)
    rf.set_generation_method(spectral=rf_config["spectral"])
    chain.set_crf_data_weight(rf)
    chain.set_update_type(rf_config["update_type"])
    _ = chain_seed
    return chain, rf
