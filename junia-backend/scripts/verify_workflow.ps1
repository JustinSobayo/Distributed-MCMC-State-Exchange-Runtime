param([string]$RuntimeDir = $env:MCMC_RUNTIME_DIR)
$ErrorActionPreference = "Stop"
$backend = Split-Path $PSScriptRoot -Parent
$runtime = $RuntimeDir
if (-not $runtime) { $runtime = (Join-Path $backend "..\..\..\justin-runtime-review") }
$runtime = (Resolve-Path $runtime).Path
if (-not (Test-Path "$runtime\MCMC_implementation\data\sgs_bed.txt")) { throw "Runtime checkout not found" }
$inputData = (Resolve-Path "$backend\..\MCMC_implementation\data").Path
$name = "junia-verify-" + [guid]::NewGuid().ToString("N").Substring(0,8)
Push-Location $backend
try {
    docker build -f Dockerfile.mcmc -t junia-mcmc .
    if ($LASTEXITCODE -ne 0) { throw "Docker build failed" }
    docker run --rm -d --name $name --mount "type=bind,source=$runtime,target=/runtime,readonly" --mount "type=bind,source=$backend,target=/backend" --mount "type=bind,source=$inputData,target=/MCMC_implementation/data,readonly" junia-mcmc
    if ($LASTEXITCODE -ne 0) { throw "Container start failed" }
    docker exec $name python /backend/scripts/verify_workflow.py
    if ($LASTEXITCODE -ne 0) {
        docker logs $name
        throw "Workflow verification failed; inspect logs above"
    }
} finally {
    docker stop $name
    Pop-Location
}

