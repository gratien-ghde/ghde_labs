#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$Deployment = '.\config\deployment.local.example.yaml'
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
$previousUtf8 = $env:PYTHONUTF8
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
    $env:NO_PROXY = (((([string]$env:NO_PROXY -split ',') + @('localhost','127.0.0.1','::1')) |
        ForEach-Object { $_.Trim() } | Where-Object { $_ } | Select-Object -Unique) -join ',')

    Write-Host 'GHDE-Labs - Portail participant' -ForegroundColor Green
    Write-Host "Profil : $profilePath"
    Write-Host 'L''adresse et le port sont definis dans ce profil.'
    Write-Host 'Ctrl+C pour arreter le serveur.'
    & $python -m ghde_labs participant-portal --deployment $profilePath
    if ($LASTEXITCODE -ne 0) { throw "Le portail a retourne le code $LASTEXITCODE." }
}
finally {
    $env:PYTHONUTF8 = $previousUtf8
    $env:NO_PROXY = $previousNoProxy
    Pop-Location
}
