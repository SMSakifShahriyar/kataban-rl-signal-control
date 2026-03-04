param(
    [ValidateSet("fixed", "rl")]
    [string]$Controller,
    [int]$Seed = 1,
    [int]$Width = 960,
    [int]$Height = 720,
    [double]$Speed = 5.0,
    [double]$CaptureInterval = 1.0
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    throw "ffmpeg not found in PATH."
}

$inDir = "frames\$Controller\peak\seed_$Seed"
if (-not (Test-Path $inDir)) {
    throw "Frame folder not found: frames\$Controller\peak\seed_$Seed"
}
$frames = Get-ChildItem $inDir -File -Filter "img*.png" | Sort-Object Name
$frameCount = ($frames | Measure-Object).Count
if ($frameCount -le 0) {
    throw "No frame PNGs found in $inDir"
}

$seqDir = "outputs\tmp\video_seq\${Controller}_seed_${Seed}"
if (Test-Path $seqDir) {
    Remove-Item -Recurse -Force $seqDir
}
New-Item -ItemType Directory -Path $seqDir -Force | Out-Null

$idx = 1
foreach ($f in $frames) {
    $dst = Join-Path $seqDir ("img{0:d6}.png" -f $idx)
    Copy-Item $f.FullName $dst -Force
    $idx++
}
$inPattern = "$seqDir\img%06d.png"

if (-not (Test-Path "videos")) {
    New-Item -ItemType Directory -Path "videos" | Out-Null
}

$speedFactor = [string]::Format([System.Globalization.CultureInfo]::InvariantCulture, "{0:0.####}", (1.0 / $Speed))
$inputFps = [string]::Format([System.Globalization.CultureInfo]::InvariantCulture, "{0:0.####}", (1.0 / $CaptureInterval))
$vf = "setpts=$speedFactor*PTS,fps=30,scale=${Width}:${Height}:flags=lanczos"
$outFile = "videos\peak_${Controller}_seed_${Seed}_5x.mp4"

ffmpeg -y `
  -framerate $inputFps `
  -i $inPattern `
  -vf $vf `
  -c:v libx264 `
  -pix_fmt yuv420p `
  -crf 18 `
  -preset medium `
  $outFile

if ($LASTEXITCODE -ne 0) {
    throw "ffmpeg failed while creating $outFile"
}

Write-Host "Created: $outFile"
