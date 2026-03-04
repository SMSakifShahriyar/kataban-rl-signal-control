param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("offpeak", "peak", "oversat")]
    [string]$Scenario,
    [Parameter(Mandatory = $true)]
    [int]$Seed
)

$ErrorActionPreference = "Stop"
$env:SUMO_HOME = "C:\Program Files (x86)\Eclipse\Sumo"
if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) {
    $PSNativeCommandUseErrorActionPreference = $false
}

$sumoExe = "C:\Program Files (x86)\Eclipse\Sumo\bin\sumo.exe"
if (-not (Test-Path $sumoExe)) {
    $sumoExe = "sumo"
}

$root = $PSScriptRoot
$cfg = Join-Path $root ("kataban_{0}.sumocfg" -f $Scenario)
if (-not (Test-Path $cfg)) {
    throw "Missing config: $cfg"
}

$outDir = Join-Path $root ("outputs\{0}\seed_{1}" -f $Scenario, $Seed)
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

$tripinfo = Join-Path $outDir ("tripinfo_{0}.xml" -f $Scenario)
$summary = Join-Path $outDir ("summary_{0}.xml" -f $Scenario)
$queue = Join-Path $outDir ("queue_{0}.xml" -f $Scenario)
$log = Join-Path $outDir ("sumo_{0}_seed{1}.log" -f $Scenario, $Seed)

Write-Host "Running scenario=$Scenario seed=$Seed"
Write-Host "Config: $cfg"
Write-Host "Output: $outDir"

$args = @(
    "-c", $cfg,
    "--seed", $Seed,
    "--tripinfo-output", $tripinfo,
    "--summary-output", $summary,
    "--queue-output", $queue,
    "--duration-log.statistics", "true",
    "--no-step-log", "true"
)

$oldPreference = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $sumoExe @args 2>&1 | Tee-Object -FilePath $log -Encoding utf8
$nativeExit = $LASTEXITCODE
$ErrorActionPreference = $oldPreference

if ($nativeExit -ne 0) {
    throw "SUMO exited with code $nativeExit. See $log"
}

Write-Host "Done. Files:"
Write-Host $tripinfo
Write-Host $summary
Write-Host $queue
Write-Host $log
