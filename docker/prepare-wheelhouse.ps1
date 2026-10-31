# Wheels for offline Docker builds (Linux). Pure-python wheels are portable; binaries need manylinux.
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$venvPip = Join-Path $root ".venv\Scripts\pip.exe"
if (-not (Test-Path $venvPip)) {
    Write-Error "Create .venv and pip install -e '.[dev]' first."
}
$outDir = Join-Path $PSScriptRoot "wheelhouse"
$tmpDir = Join-Path $env:TEMP "apiripple-wheel-tmp"
New-Item -ItemType Directory -Force -Path $outDir, $tmpDir | Out-Null
Get-ChildItem $outDir -Filter *.whl -ErrorAction SilentlyContinue | Remove-Item -Force
Get-ChildItem $outDir -Filter .offline-ready -ErrorAction SilentlyContinue | Remove-Item -Force

$trusted = @(
    "--trusted-host", "pypi.org",
    "--trusted-host", "pypi.python.org",
    "--trusted-host", "files.pythonhosted.org"
)
$freeze = Join-Path $env:TEMP "apiripple-freeze.txt"
& $venvPip freeze | Where-Object {
    $_ -notmatch 'tas[-_]sync' -and $_ -notmatch 'git\+'
} | Set-Content -Path $freeze -Encoding utf8

& $venvPip wheel --no-deps --wheel-dir $tmpDir -r $freeze
Get-ChildItem $tmpDir -Filter *.whl | Where-Object {
    $_.Name -match 'py3-none-any|manylinux|linux_' -and $_.Name -notmatch 'win_amd64|win32'
} | Copy-Item -Destination $outDir -Force

$platform = @(
    "--platform", "manylinux2014_x86_64",
    "--python-version", "3.13",
    "--implementation", "cp",
    "--abi", "cp313",
    "--only-binary", ":all:"
)
Push-Location $root
& $venvPip download @trusted @platform --dest $outDir "setuptools>=68" wheel 2>$null
& $venvPip download @trusted @platform --dest $outDir . 2>$null
& $venvPip wheel --no-deps --wheel-dir $outDir .
Pop-Location

$count = (Get-ChildItem $outDir -Filter *.whl).Count
if ($count -ge 25) {
    New-Item -ItemType File -Path (Join-Path $outDir ".offline-ready") -Force | Out-Null
}
Write-Host "Wheelhouse: $count wheels in $outDir"
if (-not (Test-Path (Join-Path $outDir ".offline-ready"))) {
    Write-Warning "Offline set incomplete (need linux binaries). Docker build will try online pip with trusted-host."
}
Write-Host "Build: docker compose -f docker/docker-compose.yml build"
