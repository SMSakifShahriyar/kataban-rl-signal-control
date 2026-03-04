param(
    [int]$Seed = 1,
    [int]$Begin = 1200,
    [int]$End = 1800,
    [double]$StepLength = 0.2,
    [string]$GuiSettings = ".\gui-settings-3d.xml",
    [string]$ModelPath = ".\outputs\rl\tune1_run\models\ppo_peak_final.zip",
    [double]$PreRollSec = 8,
    [Int64]$StartAtEpochMs = 0
)

$ErrorActionPreference = "Stop"

if (-not $env:SUMO_HOME -or -not (Test-Path $env:SUMO_HOME)) {
    $env:SUMO_HOME = "C:\Program Files (x86)\Eclipse\Sumo"
}
$env:Path = "$env:SUMO_HOME\bin;$env:Path"
$env:PYTHONPATH = "$env:SUMO_HOME\tools"

function Resolve-FullPathSafe([string]$PathValue) {
    if ([string]::IsNullOrWhiteSpace($PathValue)) {
        throw "Path is empty."
    }
    $p = $PathValue.Trim().Trim('"').Trim("'")
    if ([System.IO.Path]::IsPathRooted($p)) {
        return [System.IO.Path]::GetFullPath($p)
    }
    return [System.IO.Path]::GetFullPath((Join-Path -Path (Get-Location).Path -ChildPath $p))
}

$resolvedGui = Resolve-FullPathSafe $GuiSettings
if (-not (Test-Path $resolvedGui)) {
    throw "GUI settings file not found: $resolvedGui"
}

$resolvedModel = Resolve-FullPathSafe $ModelPath
if (-not (Test-Path $resolvedModel)) {
    throw "RL model not found: $resolvedModel"
}

python .\render_peak_frames.py `
  --controller rl `
  --seed $Seed `
  --begin-time $Begin `
  --start-time $End `
  --end-time $End `
  --capture-interval 999999 `
  --step-length $StepLength `
  --view-half-size 55 `
  --progress-interval 10 `
  --pre-roll-sec $PreRollSec `
  --start-at-epoch-ms $StartAtEpochMs `
  --gui-settings $resolvedGui `
  --use-osg false `
  --model-path $resolvedModel `
  --delta-time 5 `
  --min-green 30 `
  --max-green 60 `
  --yellow-time 3 `
  --all-red-time 2 `
  --out-dir .\outputs\tmp\live_dummy
