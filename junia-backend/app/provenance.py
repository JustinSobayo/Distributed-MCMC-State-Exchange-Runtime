"""Record actual source and input fingerprints without requiring git in Docker."""
import hashlib
import importlib.metadata
import json
from pathlib import Path


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def runtime_revision(root):
    git = Path(root) / ".git"
    try:
        head = (git / "HEAD").read_text().strip()
        if not head.startswith("ref: "):
            return head
        ref = head[5:]
        if (git / ref).is_file():
            return (git / ref).read_text().strip()
        for line in (git / "packed-refs").read_text().splitlines():
            if line.endswith(" " + ref):
                return line.split()[0]
    except OSError:
        pass
    return "unavailable"


def capture_provenance(runtime, prepared, config, request):
    root = Path(runtime)
    scientific = root / "MCMC_implementation"
    sources = {}
    for directory in ["adapters", "workers", "benchmarks", "gstatsMCMC", "scripts"]:
        for path in sorted((scientific / directory).rglob("*.py")):
            sources[str(path.relative_to(root)).replace("\\", "/")] = sha256(path)
    versions = {}
    for name in ["numpy", "pandas", "scipy", "xarray", "gstools", "gstatsim", "PyYAML"]:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = "not installed"
    return {"runtime_revision":runtime_revision(root), "runtime_sources_sha256":sources,
            "working_tree_modifications":"not assessed; actual source hashes recorded",
            "prepared_netcdf_sha256":sha256(prepared), "configuration_sha256":sha256(config),
            "request_sha256":sha256(request), "software_versions":versions,
            "runtime_csv_sha256":sha256(scientific / "data/StancombWillsDataGridded.csv"),
            "initial_bed_sha256":sha256(scientific / "data/sgs_bed.txt")}
