param(
    [int]$Seed = 1,
    [int]$Width = 960,
    [int]$Height = 720
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    throw "ffmpeg not found in PATH."
}

$left = "videos\peak_fixed_seed_${Seed}_5x.mp4"
$right = "videos\peak_rl_seed_${Seed}_5x.mp4"
$out = "videos\peak_fixed_vs_rl_side_by_side_2min.mp4"

if (-not (Test-Path $left)) {
    throw "Missing input: $left"
}
if (-not (Test-Path $right)) {
    throw "Missing input: $right"
}

$filter = "[0:v]scale=${Width}:${Height}[l];" +
          "[1:v]scale=${Width}:${Height}[r];" +
          "[l][r]hstack=inputs=2:shortest=1[s];" +
          "[s]drawtext=text='Fixed-time':x=40:y=40:fontsize=38:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=8[s1];" +
          "[s1]drawtext=text='PPO-RL':x=w/2+40:y=40:fontsize=38:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=8[s2];" +
          "[s2]drawtext=text='Peak\\, seed=${Seed}':x=(w-text_w)/2:y=h-60:fontsize=30:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=8"

ffmpeg -y `
  -i $left `
  -i $right `
  -filter_complex $filter `
  -c:v libx264 `
  -pix_fmt yuv420p `
  -crf 18 `
  -preset medium `
  $out

if ($LASTEXITCODE -ne 0) {
    throw "ffmpeg failed while creating $out"
}

Write-Host "Created: $out"
