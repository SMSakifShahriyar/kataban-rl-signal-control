$ErrorActionPreference = "Stop"

$root = $PSScriptRoot
$runOne = Join-Path $root "run_one.ps1"
if (-not (Test-Path $runOne)) {
    throw "Missing run script: $runOne"
}

$scenarios = @("offpeak", "peak", "oversat")
$seeds = 1..5

foreach ($scenario in $scenarios) {
    foreach ($seed in $seeds) {
        Write-Host ""
        Write-Host "=== scenario=$scenario seed=$seed ==="
        & $runOne -Scenario $scenario -Seed $seed
    }
}

Write-Host ""
Write-Host "Completed 15 runs."
