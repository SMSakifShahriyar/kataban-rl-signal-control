param(
    [int]$Seed = 1,
    [int]$Begin = 1200,
    [int]$End = 1800,
    [double]$StepLength = 0.2,
    [string]$GuiSettings = ".\gui-settings-3d.xml",
    [double]$PreRollSec = 10,
    [double]$LaunchBufferSec = 12,
    [string]$ModelPath = ".\outputs\rl\tune1_run\models\ppo_peak_final.zip"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSCommandPath

function Resolve-FullPathFromRoot([string]$BaseDir, [string]$PathValue) {
    if ([string]::IsNullOrWhiteSpace($PathValue)) {
        throw "Path is empty."
    }
    $p = $PathValue.Trim().Trim('"').Trim("'")
    if ([System.IO.Path]::IsPathRooted($p)) {
        return [System.IO.Path]::GetFullPath($p)
    }
    return [System.IO.Path]::GetFullPath((Join-Path -Path $BaseDir -ChildPath $p))
}

$guiAbs = Resolve-FullPathFromRoot -BaseDir $root -PathValue $GuiSettings
$modelAbs = Resolve-FullPathFromRoot -BaseDir $root -PathValue $ModelPath

$totalLeadSec = $PreRollSec + $LaunchBufferSec
$startAtEpochMs = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() + [Int64]([Math]::Round($totalLeadSec * 1000.0))
$startAtLocal = [DateTimeOffset]::FromUnixTimeMilliseconds($startAtEpochMs).ToLocalTime().ToString("HH:mm:ss.fff")

$fixedCmd = @"
Set-Location '$root'
.\run_fixed_peak_live.ps1 -Seed $Seed -Begin $Begin -End $End -StepLength $StepLength -GuiSettings '$guiAbs' -PreRollSec 0 -StartAtEpochMs $startAtEpochMs
"@

$rlCmd = @"
Set-Location '$root'
.\run_rl_peak_live.ps1 -Seed $Seed -Begin $Begin -End $End -StepLength $StepLength -GuiSettings '$guiAbs' -PreRollSec 0 -StartAtEpochMs $startAtEpochMs -ModelPath '$modelAbs'
"@

Start-Process powershell.exe -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $fixedCmd)
Start-Process powershell.exe -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $rlCmd)

Write-Host "Launched both runs."
Write-Host "Start recorder now. Both simulations are synced to start at $startAtLocal (local time)."
Write-Host "Lead time = LaunchBufferSec(${LaunchBufferSec}s) + PreRollSec(${PreRollSec}s) = ${totalLeadSec}s."
