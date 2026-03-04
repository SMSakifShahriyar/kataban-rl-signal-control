param(
    [int]$Seed = 1,
    [int]$StartTime = 1200,
    [int]$EndTime = 1800,
    [double]$StepLength = 1.0,
    [double]$CaptureInterval = 1.0,
    [double]$ViewHalfSize = 55.0,
    [string]$GuiSettings = "gui-settings-3d.xml",
    [string]$ModelPath = "outputs\rl\tune1_run\models\ppo_peak_final.zip",
    [ValidateSet("true", "false")]
    [string]$UseOsg = "true"
)

$ErrorActionPreference = "Stop"

$env:SUMO_HOME = "C:\Program Files (x86)\Eclipse\Sumo"
$env:Path = "$env:SUMO_HOME\bin;$env:Path"
$env:PYTHONPATH = "$env:SUMO_HOME\tools"

$resolvedGui = [System.IO.Path]::GetFullPath((Join-Path (Get-Location) $GuiSettings))
if (-not (Test-Path $resolvedGui)) {
    Write-Warning "gui settings not found"
    Write-Host "cwd: $(Get-Location)"
    Write-Host "resolved_gui_settings: $resolvedGui"
    $xmlDir = Split-Path -Parent $resolvedGui
    if (Test-Path $xmlDir) {
        Write-Host "xml files in ${xmlDir}:"
        Get-ChildItem -Path $xmlDir -Filter *.xml | Select-Object -ExpandProperty Name
    } else {
        Write-Host "xml directory not found: ${xmlDir}"
    }
}

$outDir = "frames\rl\peak\seed_$Seed"
if (Test-Path $outDir) {
    Remove-Item -Recurse -Force $outDir
}
New-Item -ItemType Directory -Path $outDir -Force | Out-Null

python render_peak_frames.py `
    --controller rl `
    --seed $Seed `
    --begin-time $StartTime `
    --start-time $StartTime `
    --end-time $EndTime `
    --capture-stride 1 `
    --capture-interval $CaptureInterval `
    --step-length $StepLength `
    --width 960 `
    --height 720 `
    --view-half-size $ViewHalfSize `
    --gui-settings $resolvedGui `
    --use-osg $UseOsg `
    --model-path $ModelPath `
    --delta-time 5 `
    --min-green 30 `
    --max-green 60 `
    --yellow-time 3 `
    --all-red-time 2 `
    --out-dir $outDir

if ($LASTEXITCODE -ne 0) {
    throw "render_peak_frames.py failed for rl controller."
}
