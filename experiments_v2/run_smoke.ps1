$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
python benchmark_framework/scripts/check_environment.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m benchmark_framework.experiments.runner --profile smoke @args
Write-Host "Smoke raw/summary under results_v2/"
