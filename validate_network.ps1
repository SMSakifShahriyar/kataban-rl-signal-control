param(
    [string]$NetFile = "e:\WorkSamples_SakifShahriyar\sumo_starter\net.net.xml",
    [string]$OsmFile = "e:\WorkSamples_SakifShahriyar\sumo_starter\kataban_area.osm"
)

$ErrorActionPreference = "Stop"
$env:SUMO_HOME = "C:\Program Files (x86)\Eclipse\Sumo"

if (-not (Test-Path $NetFile)) {
    throw "Network file not found: $NetFile"
}

[xml]$net = Get-Content $NetFile

$tlLogicCount = @($net.net.tlLogic).Count
$tlJunctionCount = @($net.net.junction | Where-Object { $_.type -like "traffic_light*" }).Count
$conns = @($net.net.connection | Where-Object { $_.from -and $_.to })
$dirGroups = $conns | Group-Object dir | Sort-Object Name
$edges = @($net.net.edge | Where-Object { -not $_.function -or $_.function -ne "internal" })

$laneSpeeds = foreach ($edge in $edges) {
    foreach ($lane in @($edge.lane)) {
        if ($lane.speed) { [double]$lane.speed }
    }
}

$minSpeed = if ($laneSpeeds) { ($laneSpeeds | Measure-Object -Minimum).Minimum } else { $null }
$avgSpeed = if ($laneSpeeds) { [math]::Round(($laneSpeeds | Measure-Object -Average).Average, 2) } else { $null }
$maxSpeed = if ($laneSpeeds) { ($laneSpeeds | Measure-Object -Maximum).Maximum } else { $null }

Write-Host "TL_LOGIC_COUNT=$tlLogicCount"
Write-Host "TL_JUNCTION_COUNT=$tlJunctionCount"
Write-Host "EDGE_COUNT=$($edges.Count)"
Write-Host "CONNECTION_COUNT=$($conns.Count)"
Write-Host "DIR_COUNTS:"
foreach ($g in $dirGroups) {
    Write-Host "  $($g.Name): $($g.Count)"
}
Write-Host "SPEED_MPS_MIN=$minSpeed"
Write-Host "SPEED_MPS_AVG=$avgSpeed"
Write-Host "SPEED_MPS_MAX=$maxSpeed"

$netcheck = "C:\Program Files (x86)\Eclipse\Sumo\tools\net\netcheck.py"
if (Test-Path $netcheck) {
    Write-Host "`nConnectivity check:"
    python $netcheck $NetFile
} else {
    Write-Host "`nConnectivity check skipped: netcheck.py not found at $netcheck"
}

if (Test-Path $OsmFile) {
    [xml]$osm = Get-Content $OsmFile
    $edgeGroups = @{}
    foreach ($e in $edges) {
        $id = [string]$e.id
        $isNeg = $id.StartsWith("-")
        $base = $id.TrimStart("-").Split("#")[0]
        if (-not $edgeGroups.ContainsKey($base)) {
            $edgeGroups[$base] = [ordered]@{ pos = 0; neg = 0 }
        }
        if ($isNeg) { $edgeGroups[$base].neg++ } else { $edgeGroups[$base].pos++ }
    }

    $onewayViolations = @()
    foreach ($kv in $edgeGroups.GetEnumerator()) {
        $way = $osm.osm.way | Where-Object { $_.id -eq $kv.Key }
        if (-not $way) { continue }
        $tags = @{}
        foreach ($t in $way.tag) { $tags[$t.k] = $t.v }
        if ($tags.ContainsKey("oneway") -and $tags["oneway"] -eq "yes" -and $kv.Value.neg -gt 0) {
            $onewayViolations += $kv.Key
        }
    }

    if ($onewayViolations.Count -eq 0) {
        Write-Host "ONEWAY_CHECK=PASS"
    } else {
        Write-Host "ONEWAY_CHECK=FAIL ($($onewayViolations.Count) violations)"
        $onewayViolations | ForEach-Object { Write-Host "  oneway violation base id: $_" }
    }
} else {
    Write-Host "ONEWAY_CHECK=SKIPPED (OSM file not found: $OsmFile)"
}
