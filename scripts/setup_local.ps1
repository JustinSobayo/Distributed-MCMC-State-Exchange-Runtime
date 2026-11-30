# Fast local setup (Windows): create gstatsMCMC env and run synthetic PT smoke.
# Usage (from repo root, PowerShell):
#   powershell -ExecutionPolicy Bypass -File scripts\setup_local.ps1
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root
$EnvName = if ($env:ENV_NAME) { $env:ENV_NAME } else { "gstatsMCMC" }

Write-Host "==> repo: $Root"

$conda = Get-Command conda -ErrorAction SilentlyContinue
if ($conda) {
  $envs = & conda env list | ForEach-Object { ($_ -split '\s+')[0] }
  if ($envs -notcontains $EnvName) {
    Write-Host "==> creating conda env from MCMC_implementation\environment.yml"
    & conda env create -f "MCMC_implementation\environment.yml"
  } else {
    Write-Host "==> conda env '$EnvName' already exists"
  }
  & conda activate $EnvName
  $Python = (Get-Command python).Source
} else {
  $Python = (Get-Command python -ErrorAction SilentlyContinue).Source
  if (-not $Python) { throw "Need conda or python on PATH" }
  Write-Host "==> no conda; using $Python + pip"
  & $Python -m pip install -r requirements.txt
  & $Python -m pip install -r MCMC_implementation\requirements-baseline.txt
}

Write-Host "==> python: $Python"
& $Python -c "import numpy, yaml; print('imports ok')"

$env:PYTHONPATH = Join-Path $Root "MCMC_implementation"
if ($env:PYTHONPATH_OLD) { } # keep simple

Write-Host "==> synthetic 2-replica PT smoke (5 rounds)"
& $Python MCMC_implementation\scripts\run_two_replica_pt.py `
  --config MCMC_implementation\configs\two_replica_pt_synthetic.yaml

Write-Host ""
Write-Host "Setup complete."
Write-Host "  conda activate $EnvName"
Write-Host "  `$env:PYTHONPATH = '$Root\MCMC_implementation'"
