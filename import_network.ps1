param(
    [string]$OsmFile = "$env:USERPROFILE\Downloads\map.osm",
    [string]$OutDir = "e:\WorkSamples_SakifShahriyar\sumo_starter"
)

$ErrorActionPreference = "Stop"

$sumoBin = "C:\Program Files (x86)\Eclipse\Sumo\bin"
$netconvert = Join-Path $sumoBin "netconvert.exe"
$env:SUMO_HOME = "C:\Program Files (x86)\Eclipse\Sumo"

if (-not (Test-Path $netconvert)) {
    throw "netconvert.exe not found at $netconvert"
}
if (-not (Test-Path $OsmFile)) {
    throw "OSM file not found: $OsmFile"
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Copy-Item -Force $OsmFile (Join-Path $OutDir "kataban_area.osm")

& $netconvert `
    --osm-files (Join-Path $OutDir "kataban_area.osm") `
    --keep-edges.components 1 `
    -o (Join-Path $OutDir "net.net.xml")

Write-Host "Wrote:" (Join-Path $OutDir "net.net.xml")
