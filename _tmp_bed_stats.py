import json
from pathlib import Path

import numpy as np

a = np.load("results/four_replica_stancomb_pt_r2000_T1.35/beds/cold_bed.npy").astype(np.float64)
b = np.load("results/four_replica_stancomb_pt_r2000_T1.05/beds/cold_bed.npy").astype(np.float64)
d = b - a
lines = [
    f"shape {a.shape}",
    f"sparse min/max/mean/std {a.min():.3f} {a.max():.3f} {a.mean():.3f} {a.std():.3f}",
    f"dense  min/max/mean/std {b.min():.3f} {b.max():.3f} {b.mean():.3f} {b.std():.3f}",
    f"diff mae/rmse/maxabs {np.mean(np.abs(d)):.3f} {np.sqrt(np.mean(d**2)):.3f} {np.max(np.abs(d)):.3f}",
    f"corr {np.corrcoef(a.ravel(), b.ravel())[0,1]:.6f}",
    f"frac |d|>10 {np.mean(np.abs(d)>10):.4f}",
    f"frac |d|>50 {np.mean(np.abs(d)>50):.4f}",
    f"frac |d|>100 {np.mean(np.abs(d)>100):.4f}",
]
for p in (
    Path("results/four_replica_stancomb_pt_r2000_T1.35/beds/manifest.json"),
    Path("results/four_replica_stancomb_pt_r2000_T1.05/beds/manifest.json"),
):
    m = json.loads(p.read_text())
    lines.append(f"{p.parent.parent.name} cold_E={m.get('cold_energy')} worker={m.get('cold_worker')}")
Path("_tmp_bed_stats.txt").write_text("\n".join(lines) + "\n")
print("ok")
