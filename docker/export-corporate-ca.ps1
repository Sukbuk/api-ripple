# Export TLS roots needed for Docker builds behind SSL inspection (corp proxy).
# Writes PEM files to docker/certs/ (gitignored). Re-run after proxy cert rotation.
param(
    [string]$HostName = "files.pythonhosted.org",
    [int]$Port = 443
)

$ErrorActionPreference = "Stop"
$outDir = Join-Path $PSScriptRoot "certs"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

function Export-PemCert([System.Security.Cryptography.X509Certificates.X509Certificate2]$Cert, [string]$Label) {
    $safe = ($Label -replace '[^\w\-]', '_').Substring(0, [Math]::Min(48, $Label.Length))
    $path = Join-Path $outDir "${safe}.crt"
    $pem = "-----BEGIN CERTIFICATE-----`n"
    $pem += [Convert]::ToBase64String($Cert.RawData, [Base64FormattingOptions]::InsertLineBreaks)
    $pem += "`n-----END CERTIFICATE-----`n"
    Set-Content -Path $path -Value $pem -NoNewline -Encoding ascii
    Write-Host "Wrote $path ($($Cert.Subject))"
}

$seen = @{}
$tcp = New-Object System.Net.Sockets.TcpClient($HostName, $Port)
$ssl = New-Object System.Net.Security.SslStream($tcp.GetStream(), $false, (
        [System.Net.Security.RemoteCertificateValidationCallback] { param($s, $c, $ch, $e) $true }
    ))
try {
    $ssl.AuthenticateAsClient($HostName)
    $leaf = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 $ssl.RemoteCertificate
    $chain = New-Object System.Security.Cryptography.X509Certificates.X509Chain
    $chain.ChainPolicy.RevocationMode = [System.Security.Cryptography.X509Certificates.X509RevocationMode]::NoCheck
    $chain.ChainPolicy.VerificationFlags = [System.Security.Cryptography.X509Certificates.X509VerificationFlags]::AllFlags
    if (-not $chain.Build($leaf)) {
        Write-Warning "Could not build chain for $HostName; exporting leaf only."
        Export-PemCert $leaf "pypi-leaf"
        exit 0
    }
    $i = 0
    foreach ($elem in $chain.ChainElements) {
        $thumb = $elem.Certificate.Thumbprint
        if ($seen[$thumb]) { continue }
        $seen[$thumb] = $true
        $subj = $elem.Certificate.Subject
        if ($subj -match "pythonhosted\.org|pypi\.org|\*\.") {
            continue
        }
        Export-PemCert $elem.Certificate "chain-$i"
        $i++
    }
    foreach ($storePath in @("Cert:\LocalMachine\Root", "Cert:\CurrentUser\Root")) {
        Get-ChildItem $storePath -ErrorAction SilentlyContinue | Where-Object {
            $_.Subject -match "47356Root"
        } | ForEach-Object {
            if (-not $seen[$_.Thumbprint]) {
                $seen[$_.Thumbprint] = $true
                Export-PemCert $_ "root-47356"
            }
        }
    }
}
finally {
    $ssl.Dispose()
    $tcp.Dispose()
}

# Common named corporate roots on Windows (in addition to chain walk)
$patterns = @(
    "Forward Trust", "47356", "Zscaler", "Netskope", "Blue Coat", "Forcepoint",
    "Fortinet", "Cisco", "Umbrella", "Proxy", "inspect", "Palo Alto"
)
foreach ($storePath in @("Cert:\LocalMachine\Root", "Cert:\CurrentUser\Root")) {
    Get-ChildItem $storePath -ErrorAction SilentlyContinue | Where-Object {
        $s = $_.Subject
        foreach ($p in $patterns) { if ($s -match $p) { return $true } }
        $false
    } | ForEach-Object {
        if ($seen[$_.Thumbprint]) { return }
        $seen[$_.Thumbprint] = $true
        Export-PemCert $_ ("win-" + ($_.Thumbprint))
    }
}

Write-Host "Done. Rebuild: docker compose -f docker/docker-compose.yml build"
