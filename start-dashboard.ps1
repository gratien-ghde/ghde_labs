#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$Deployment = '.\config\deployment.local.example.yaml',
    [ValidateRange(1, 65535)]
    [int]$Port = 8765,
    [switch]$SkipSystemProxy
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
$previousUtf8 = $env:PYTHONUTF8
$previousHttpProxy = $env:HTTP_PROXY
$previousHttpsProxy = $env:HTTPS_PROXY
$previousNoProxy = $env:NO_PROXY
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'Environnement Python introuvable. Creez .venv et installez GHDE-Labs.'
    }
    if (-not (Test-Path -LiteralPath $Deployment -PathType Leaf)) {
        throw "Profil de deploiement introuvable : $Deployment"
    }
    $profilePath = (Resolve-Path -LiteralPath $Deployment).Path
    $env:PYTHONUTF8 = '1'

    # Preserve the previous launcher system-proxy support, without
    # overwriting a manually configured HTTP(S) proxy.
    if (-not $SkipSystemProxy -and -not $env:HTTP_PROXY -and -not $env:HTTPS_PROXY) {
        try {
            $uri = [Uri]'https://auth.docker.io/token'
            $proxy = [System.Net.WebRequest]::GetSystemWebProxy()
            if (-not $proxy.IsBypassed($uri)) {
                $proxyUrl = $proxy.GetProxy($uri).AbsoluteUri
                $env:HTTP_PROXY = $proxyUrl
                $env:HTTPS_PROXY = $proxyUrl
                Write-Host 'Proxy systeme detecte.' -ForegroundColor Cyan
            }
        }
        catch {
            Write-Warning 'Detection du proxy indisponible. Demarrage sans modification du proxy.'
        }
    }
    $env:NO_PROXY = (((([string]$env:NO_PROXY -split ',') + @('localhost','127.0.0.1','::1')) |
        ForEach-Object { $_.Trim() } | Where-Object { $_ } | Select-Object -Unique) -join ',')

    Write-Host "GHDE-Labs - Dashboard formateur : http://127.0.0.1:$Port" -ForegroundColor Green
    Write-Host "Profil : $profilePath"
    Write-Host 'Ctrl+C pour arreter le serveur.'
    & $python -m ghde_labs dashboard --deployment $profilePath --port $Port
    if ($LASTEXITCODE -ne 0) { throw "Le dashboard a retourne le code $LASTEXITCODE." }
}
finally {
    $env:PYTHONUTF8 = $previousUtf8
    $env:HTTP_PROXY = $previousHttpProxy
    $env:HTTPS_PROXY = $previousHttpsProxy
    $env:NO_PROXY = $previousNoProxy
    Pop-Location
}
