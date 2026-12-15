$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

# Detect Windows system proxy
$uri = [Uri]"https://auth.docker.io/token"
$proxy = [System.Net.WebRequest]::GetSystemWebProxy()

if (-not $proxy.IsBypassed($uri)) {
    $proxyUrl = $proxy.GetProxy($uri).AbsoluteUri

    $env:HTTP_PROXY = $proxyUrl
    $env:HTTPS_PROXY = $proxyUrl
    $env:NO_PROXY = "localhost,127.0.0.1,::1"

    Write-Host "System proxy configured: $proxyUrl" -ForegroundColor Green
}
else {
    Write-Host "No system proxy required" -ForegroundColor Cyan
}

# Start GHDE-Labs
& ".\.venv\Scripts\python.exe" -m ghde_labs dashboard