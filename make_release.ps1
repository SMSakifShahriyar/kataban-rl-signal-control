$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Resolve-FirstPath {
    param(
        [string[]]$Candidates,
        [string]$SearchPattern
    )

    foreach ($c in $Candidates) {
        $p = Join-Path $Root $c
        if (Test-Path $p) {
            return (Resolve-Path $p).Path
        }
    }

    if ($SearchPattern) {
        $found = Get-ChildItem -Path $Root -Recurse -File -Filter $SearchPattern | Select-Object -First 1
        if ($found) {
            return $found.FullName
        }
    }

    throw "Could not resolve required file. Candidates: $($Candidates -join ', ') Pattern: $SearchPattern"
}

function Resolve-ReadablePath {
    param(
        [string[]]$Candidates
    )

    foreach ($c in $Candidates) {
        $p = Join-Path $Root $c
        if (!(Test-Path $p)) {
            continue
        }
        try {
            $fs = [System.IO.File]::Open($p, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
            $fs.Close()
            return (Resolve-Path $p).Path
        } catch {
            continue
        }
    }
    throw "Could not resolve a readable file from candidates: $($Candidates -join ', ')"
}

function Ensure-Dir {
    param([string]$PathToCreate)
    if (!(Test-Path $PathToCreate)) {
        New-Item -ItemType Directory -Path $PathToCreate | Out-Null
    }
}

$ReleaseRoot = Join-Path $Root "release"
$BundleDir = Join-Path $ReleaseRoot "kataban_rl_release"
$ZipPath = Join-Path $ReleaseRoot "kataban_rl_release.zip"

if (Test-Path $BundleDir) {
    Remove-Item -Recurse -Force $BundleDir
}
if (Test-Path $ZipPath) {
    Remove-Item -Force $ZipPath
}

Ensure-Dir $ReleaseRoot
Ensure-Dir $BundleDir

$NetworkFile = Resolve-FirstPath -Candidates @("kataban_joined_nomicros.net.xml") -SearchPattern "kataban_joined_nomicros.net.xml"
$RouteOffpeak = Resolve-FirstPath -Candidates @("demand\routes_offpeak.rou.xml", "routes_offpeak.rou.xml") -SearchPattern "routes_offpeak.rou.xml"
$RoutePeak = Resolve-FirstPath -Candidates @("demand\routes_peak.rou.xml", "routes_peak.rou.xml") -SearchPattern "routes_peak.rou.xml"
$RouteOversat = Resolve-FirstPath -Candidates @("demand\routes_oversat_910.rou.xml", "routes_oversat_910.rou.xml") -SearchPattern "routes_oversat_910.rou.xml"
$ActuatedFile = Resolve-FirstPath -Candidates @("actuated_controller.py") -SearchPattern "actuated_controller.py"
$RLModel = Resolve-ReadablePath -Candidates @(
    "outputs\rl\tune1_run\models\ppo_peak_final.zip",
    "outputs\rl\tune1_run\models\ppo_peak_150000_steps.zip",
    "outputs\rl\tune1\models\ppo_peak_final.zip",
    "outputs\rl\tune1\models\ppo_peak_150000_steps.zip"
)
$FinalMethods = Resolve-FirstPath -Candidates @("FINAL_METHODS.md") -SearchPattern "FINAL_METHODS.md"
$ResultsMd = Resolve-FirstPath -Candidates @("RESULTS.md") -SearchPattern "RESULTS.md"
$ReadmeMd = Resolve-FirstPath -Candidates @("README.md") -SearchPattern "README.md"
$RunsCsv = Resolve-FirstPath -Candidates @("results\rl_vs_baselines_all_runs.csv") -SearchPattern "rl_vs_baselines_all_runs.csv"
$AggCsv = Resolve-FirstPath -Candidates @("results\rl_vs_baselines_all_aggregate.csv") -SearchPattern "rl_vs_baselines_all_aggregate.csv"

$BundleNetwork = Join-Path $BundleDir "network"
$BundleDemand = Join-Path $BundleDir "demand"
$BundleSignals = Join-Path $BundleDir "signals"
$BundleControllers = Join-Path $BundleDir "controllers"
$BundleModels = Join-Path $BundleDir "models"
$BundleDocs = Join-Path $BundleDir "docs"
$BundleResults = Join-Path $BundleDir "results"
$BundleFigures = Join-Path $BundleDir "figures"

@(
    $BundleNetwork,
    $BundleDemand,
    $BundleSignals,
    $BundleControllers,
    $BundleModels,
    $BundleDocs,
    $BundleResults,
    $BundleFigures
) | ForEach-Object { Ensure-Dir $_ }

Copy-Item $NetworkFile -Destination (Join-Path $BundleNetwork "kataban_joined_nomicros.net.xml") -Force
Copy-Item $RouteOffpeak -Destination (Join-Path $BundleDemand "routes_offpeak.rou.xml") -Force
Copy-Item $RoutePeak -Destination (Join-Path $BundleDemand "routes_peak.rou.xml") -Force
Copy-Item $RouteOversat -Destination (Join-Path $BundleDemand "routes_oversat_910.rou.xml") -Force

$TlsFiles = Get-ChildItem -Path $Root -File -Filter "tls*.add.xml"
if ($TlsFiles.Count -eq 0) {
    throw "No tls*.add.xml files found."
}
foreach ($f in $TlsFiles) {
    Copy-Item $f.FullName -Destination (Join-Path $BundleSignals $f.Name) -Force
}

Copy-Item $ActuatedFile -Destination (Join-Path $BundleControllers "actuated_controller.py") -Force
Copy-Item $RLModel -Destination (Join-Path $BundleModels "ppo_peak_final.zip") -Force

Copy-Item $FinalMethods -Destination (Join-Path $BundleDocs "FINAL_METHODS.md") -Force
Copy-Item $ResultsMd -Destination (Join-Path $BundleDocs "RESULTS.md") -Force
Copy-Item $ReadmeMd -Destination (Join-Path $BundleDir "README.md") -Force

Copy-Item $RunsCsv -Destination (Join-Path $BundleResults "rl_vs_baselines_all_runs.csv") -Force
Copy-Item $AggCsv -Destination (Join-Path $BundleResults "rl_vs_baselines_all_aggregate.csv") -Force

if (!(Test-Path (Join-Path $Root "figures"))) {
    throw "figures folder not found."
}
Copy-Item (Join-Path $Root "figures\*") -Destination $BundleFigures -Recurse -Force

$zipDone = $false
for ($i = 1; $i -le 5; $i++) {
    try {
        Compress-Archive -Path (Join-Path $BundleDir "*") -DestinationPath $ZipPath -Force
        $zipDone = $true
        break
    } catch {
        Start-Sleep -Seconds 2
    }
}
if (-not $zipDone) {
    throw "Failed to create zip after retries: $ZipPath"
}

Write-Host "Release bundle created:"
Write-Host "  Folder: $BundleDir"
Write-Host "  Zip:    $ZipPath"
