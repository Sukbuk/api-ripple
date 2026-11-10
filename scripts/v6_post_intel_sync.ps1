# v6 P0.2: validate version links and inbox counts on a DB copy (not the live workspace).
param(
    [string]$SourceId = "oauth_v2",
    [string]$DataDir = "data"
)

$ErrorActionPreference = "Stop"
$copy = Join-Path $env:TEMP ("apiripple-v6-check-" + [guid]::NewGuid().ToString("n"))
New-Item -ItemType Directory -Path $copy | Out-Null
Copy-Item -Recurse (Join-Path $DataDir "state.db") (Join-Path $copy "state.db")
Write-Host "Copy at $copy — run: apiripple run -s $SourceId with APIRIPPLE_DATA_DIR=$copy"
Write-Host "Then query: SELECT COUNT(*) FROM changes WHERE is_baseline=0;"
Write-Host "            SELECT COUNT(*) FROM changes WHERE after_version_id IS NOT NULL;"
