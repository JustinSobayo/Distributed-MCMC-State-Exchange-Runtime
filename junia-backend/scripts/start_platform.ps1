param([string]$RuntimeDir = $env:MCMC_RUNTIME_DIR, [int]$Port = 8003)
$ErrorActionPreference = "Stop"
$backend = Split-Path $PSScriptRoot -Parent
if (-not $RuntimeDir) { $RuntimeDir = Join-Path $backend "..\..\..\justin-runtime-review" }
$runtime = (Resolve-Path $RuntimeDir).Path
$inputData = (Resolve-Path "$backend\..\MCMC_implementation\data").Path
$output = Join-Path $backend "generated"
New-Item -ItemType Directory -Force $output | Out-Null
Push-Location $backend
try {
    docker build -f Dockerfile.mcmc -t junia-mcmc .
    if ($LASTEXITCODE -ne 0) { throw "Build failed; verify base images exist" }
    Write-Host "Research workbench: http://127.0.0.1:$Port/platform/"
    Write-Host "API documentation: http://127.0.0.1:$Port/docs"
    docker run --rm -p "${Port}:8000" --mount "type=bind,source=$runtime,target=/runtime,readonly" --mount "type=bind,source=$inputData,target=/MCMC_implementation/data,readonly" --mount "type=bind,source=$output,target=/backend/generated" junia-mcmc
    if ($LASTEXITCODE -ne 0) { throw "Container exited with an error" }
} finally { Pop-Location }
