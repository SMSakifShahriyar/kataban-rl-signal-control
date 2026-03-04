param(
    [int]$Seed = 1,
    [string]$GuiSettings = "gui-settings-3d.xml",
    [int]$StartTime = 1200,
    [int]$EndTime = 1800,
    [ValidateSet("true", "false")]
    [string]$UseOsg = "true",
    [double]$StepLength = 1.0,
    [double]$CaptureInterval = 5.0,
    [double]$ViewHalfSize = 55.0,
    [double]$Speed = 5.0,
    [int]$ChunkSeconds = 60,
    [int]$NoProgressTimeoutSec = 90,
    [int]$MaxRetriesPerChunk = 3,
    [string]$ModelPath = "outputs\rl\tune1_run\models\ppo_peak_final.zip"
)

$ErrorActionPreference = "Stop"
$script:Root = Split-Path -Parent $PSCommandPath

function Stop-StaleRenderProcesses {
    $stale = Get-CimInstance Win32_Process | Where-Object {
        ($_.Name -match "python.exe|sumo-gui.exe") -and
        ($_.CommandLine -match "render_peak_frames.py|kataban_joined_nomicros.net.xml")
    }
    if ($stale) {
        Write-Host "Stopping stale render processes..."
        foreach ($p in $stale) {
            try {
                Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop
            } catch {
            }
        }
        Start-Sleep -Seconds 2
    }
}

function Ensure-SumoEnv {
    if (-not $env:SUMO_HOME -or -not (Test-Path $env:SUMO_HOME)) {
        $env:SUMO_HOME = "C:\Program Files (x86)\Eclipse\Sumo"
    }
    if (-not (Test-Path (Join-Path $env:SUMO_HOME "bin\sumo-gui.exe"))) {
        throw "SUMO not found. Set SUMO_HOME to your SUMO install path."
    }
    $env:Path = "$env:SUMO_HOME\bin;$env:Path"
    $env:PYTHONPATH = "$env:SUMO_HOME\tools"
}

function Resolve-PathSafe([string]$pathValue) {
    $candidate = [System.IO.Path]::GetFullPath((Join-Path (Get-Location) $pathValue))
    return $candidate
}

function Get-FrameCount([string]$outDir) {
    if (-not (Test-Path $outDir)) { return 0 }
    return (Get-ChildItem -Path $outDir -File -Filter "img*.png" -ErrorAction SilentlyContinue | Measure-Object).Count
}

function Get-MaxFrameIndex([string]$outDir) {
    if (-not (Test-Path $outDir)) { return 0 }
    $maxIdx = 0
    Get-ChildItem -Path $outDir -File -Filter "img*.png" -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.BaseName -match "^img(\d+)$") {
            $idx = [int]$matches[1]
            if ($idx -gt $maxIdx) { $maxIdx = $idx }
        }
    }
    return $maxIdx
}

function Remove-FramesFromIndex([string]$outDir, [int]$startIndex) {
    if (-not (Test-Path $outDir)) { return }
    $toDelete = Get-ChildItem -Path $outDir -File -Filter "img*.png" | Where-Object {
        $name = $_.BaseName
        if ($name -match "^img(\d+)$") {
            [int]$idx = $matches[1]
            return $idx -ge $startIndex
        }
        return $false
    }
    if ($toDelete) {
        $toDelete | Remove-Item -Force
    }
}

function New-PythonArgs(
    [string]$Controller,
    [int]$ChunkStart,
    [int]$ChunkEnd,
    [string]$OutDir,
    [int]$FrameStartIndex,
    [double]$CaptureIntervalValue,
    [string]$ResolvedGui
) {
    $args = @(
        "render_peak_frames.py",
        "--controller", $Controller,
        "--seed", "$Seed",
        "--begin-time", "$ChunkStart",
        "--start-time", "$ChunkStart",
        "--end-time", "$ChunkEnd",
        "--capture-stride", "1",
        "--capture-interval", "$CaptureIntervalValue",
        "--step-length", "$StepLength",
        "--width", "960",
        "--height", "720",
        "--view-half-size", "$ViewHalfSize",
        "--frame-start-index", "$FrameStartIndex",
        "--progress-interval", "10",
        "--gui-settings", $ResolvedGui,
        "--use-osg", "$UseOsg",
        "--out-dir", $OutDir
    )
    if ($Controller -eq "rl") {
        $args += @(
            "--model-path", $ModelPath,
            "--delta-time", "5",
            "--min-green", "30",
            "--max-green", "60",
            "--yellow-time", "3",
            "--all-red-time", "2"
        )
    }
    return ,$args
}

function Invoke-RenderChunk(
    [string]$Controller,
    [int]$ChunkStart,
    [int]$ChunkEnd,
    [string]$OutDir,
    [int]$FrameStartIndex,
    [double]$CaptureIntervalValue,
    [string]$ResolvedGui
) {
    for ($attempt = 1; $attempt -le $MaxRetriesPerChunk; $attempt++) {
        $startCount = Get-FrameCount $OutDir
        Write-Host "[$Controller] chunk ${ChunkStart}-${ChunkEnd}s attempt=${attempt} capture=${CaptureIntervalValue}s frameStart=${FrameStartIndex}"

        $args = New-PythonArgs -Controller $Controller -ChunkStart $ChunkStart -ChunkEnd $ChunkEnd -OutDir $OutDir -FrameStartIndex $FrameStartIndex -CaptureIntervalValue $CaptureIntervalValue -ResolvedGui $ResolvedGui
        $proc = Start-Process -FilePath "python" -ArgumentList $args -WorkingDirectory $script:Root -NoNewWindow -PassThru

        $lastFrameCount = $startCount
        $lastProgressTime = Get-Date
        $timedOut = $false
        while (-not $proc.HasExited) {
            Start-Sleep -Seconds 5
            $currentCount = Get-FrameCount $OutDir
            if ($currentCount -gt $lastFrameCount) {
                $lastFrameCount = $currentCount
                $lastProgressTime = Get-Date
                Write-Host "[$Controller] progress frames=$currentCount"
            } else {
                $idle = (New-TimeSpan -Start $lastProgressTime -End (Get-Date)).TotalSeconds
                if ($idle -ge $NoProgressTimeoutSec) {
                    Write-Warning "[$Controller] no new frames for ${idle}s; stopping chunk process."
                    $timedOut = $true
                    try {
                        Stop-Process -Id $proc.Id -Force -ErrorAction Stop
                    } catch {
                    }
                    break
                }
            }
        }

        if (-not $proc.HasExited) {
            try { $proc.WaitForExit() } catch {}
        }

        Start-Sleep -Milliseconds 500
        $endCount = Get-FrameCount $OutDir
        if (-not $timedOut -and $endCount -gt $startCount) {
            if ($null -ne $proc.ExitCode -and "$($proc.ExitCode)" -ne "" -and $proc.ExitCode -ne 0) {
                Write-Warning "[$Controller] chunk process exit code was $($proc.ExitCode), but frames were produced; accepting chunk."
            }
            $maxIdx = Get-MaxFrameIndex $OutDir
            return @{
                Success = $true
                Capture = $CaptureIntervalValue
                FrameCount = $endCount
                FrameMax = $maxIdx
            }
        }

        Remove-FramesFromIndex -OutDir $OutDir -StartIndex ($startCount + 1)
        Write-Warning "[$Controller] retrying chunk with same capture interval=${CaptureIntervalValue}s"
    }

    return @{
        Success = $false
        Capture = $CaptureIntervalValue
        FrameCount = (Get-FrameCount $OutDir)
        FrameMax = (Get-MaxFrameIndex $OutDir)
    }
}

function Render-Controller(
    [string]$Controller,
    [string]$OutDir,
    [double]$InitialCapture,
    [string]$ResolvedGui
) {
    $capture = $InitialCapture
    while ($capture -le 20) {
        if (Test-Path $OutDir) {
            Remove-Item -Recurse -Force $OutDir
        }
        New-Item -ItemType Directory -Path $OutDir -Force | Out-Null

        $ok = $true
        $frameStart = 1
        for ($chunkStart = $StartTime; $chunkStart -lt $EndTime; $chunkStart += $ChunkSeconds) {
            $chunkEnd = [Math]::Min($chunkStart + $ChunkSeconds, $EndTime)
            $result = Invoke-RenderChunk -Controller $Controller -ChunkStart $chunkStart -ChunkEnd $chunkEnd -OutDir $OutDir -FrameStartIndex $frameStart -CaptureIntervalValue $capture -ResolvedGui $ResolvedGui
            if (-not $result.Success) {
                $ok = $false
                break
            }
            $frameStart = [int]$result.FrameMax + 1
        }
        if ($ok) {
            return $capture
        }
        $capture = [Math]::Min([Math]::Ceiling($capture * 2), 20)
        Write-Warning "[$Controller] restarting full controller render with safer capture interval=${capture}s"
    }
    throw "Failed to render controller '$Controller' after escalating capture interval up to ${capture}s."
}

Ensure-SumoEnv
Stop-StaleRenderProcesses
$resolvedGui = Resolve-PathSafe $GuiSettings
if (-not (Test-Path $resolvedGui)) {
    throw "GUI settings file not found: $resolvedGui"
}
if ($UseOsg -eq "true") {
    $helpText = & "$env:SUMO_HOME\bin\sumo-gui.exe" --help 2>&1 | Out-String
    if ($helpText -notmatch "--osg-view") {
        throw "This SUMO build does not support --osg-view. Install an OSG-enabled SUMO build or run -UseOsg `$false."
    }
}

Write-Host "Rendering fixed frames (chunked with watchdog)..."
$fixedOut = Join-Path $script:Root "frames\fixed\peak\seed_$Seed"
$fixedCapture = Render-Controller -Controller "fixed" -OutDir $fixedOut -InitialCapture $CaptureInterval -ResolvedGui $resolvedGui
Write-Host "fixed render complete. final capture interval=${fixedCapture}s frames=$(Get-FrameCount $fixedOut)"

Write-Host "Rendering RL frames (chunked with watchdog)..."
$rlOut = Join-Path $script:Root "frames\rl\peak\seed_$Seed"
$rlCapture = Render-Controller -Controller "rl" -OutDir $rlOut -InitialCapture $fixedCapture -ResolvedGui $resolvedGui
Write-Host "rl render complete. final capture interval=${rlCapture}s frames=$(Get-FrameCount $rlOut)"

Write-Host "Encoding fixed video..."
.\make_video.ps1 -Controller fixed -Seed $Seed -CaptureInterval $fixedCapture -Speed $Speed

Write-Host "Encoding RL video..."
.\make_video.ps1 -Controller rl -Seed $Seed -CaptureInterval $rlCapture -Speed $Speed

Write-Host "Compositing side-by-side video..."
.\make_side_by_side.ps1 -Seed $Seed

Write-Host "Done: videos\peak_fixed_vs_rl_side_by_side_2min.mp4"
