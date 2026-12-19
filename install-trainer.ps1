#requires -Version 5.1
<#
.SYNOPSIS
Install GHDE-Labs for a Windows administrator/trainer.
.DESCRIPTION
Preserves existing .venv and runtime. Installs runtime dependencies only and
checks the catalogue and Docker. Optional image preparation uses the catalogue
and downloads/builds only missing images. Does not launch the servers or labs.
.EXAMPLE
.\install-trainer.ps1 -PythonVersion 3.13 -PrepareLabs GHDE-APPSEC-001
.EXAMPLE
.\install-trainer.ps1 -Proxy 'http://proxy.example:8080'
#>
[CmdletBinding()]
param(
    [ValidatePattern('^\d+\.\d+$')][string]$PythonVersion,
    [string]$PythonExe,
    [string]$Proxy,
    [string]$Wheelhouse,
    [string[]]$PrepareLabs = @(),
    [switch]$SkipDockerCheck
)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
$previousUtf8 = $env:PYTHONUTF8
try {
    . (Join-Path $PSScriptRoot 'scripts\windows\install-common.ps1')
    Assert-GhdeRoot -Root $PSScriptRoot
    if ($SkipDockerCheck -and $PrepareLabs.Count) { throw 'Impossible de preparer des images avec -SkipDockerCheck.' }
    if ($Proxy -and $Wheelhouse) { throw '-Proxy et -Wheelhouse ne doivent pas etre combines.' }
    Assert-GhdeLabIds -Root $PSScriptRoot -LabIds $PrepareLabs
    $env:PYTHONUTF8 = '1'
    if (-not $SkipDockerCheck) { Assert-GhdeDocker } else { Write-Warning 'Docker non verifie.' }
    $python = Initialize-GhdeVenv -Root $PSScriptRoot -PythonVersion $PythonVersion -PythonExe $PythonExe
    Install-GhdePackage -Python $python -Proxy $Proxy -Wheelhouse $Wheelhouse
    Prepare-GhdeLabs -Python $python -LabIds $PrepareLabs
    if (-not $PrepareLabs.Count) { Write-Host '[GHDE] Aucune image preparee automatiquement. Utilisez Lab catalog ou -PrepareLabs.' }
    Write-Host '[GHDE] Installation administrateur/formateur terminee pour les etapes demandees.' -ForegroundColor Green
    Write-Host 'Demarrage : .\start-dashboard.ps1 et .\start-participant-portal.ps1 dans deux consoles.'
    Write-Host 'Dashboard : http://127.0.0.1:8765/'
    Write-Host 'Documentation : Start-Process .\docs\html\administrateur-formateur.html'
} finally {
    $env:PYTHONUTF8 = $previousUtf8
    Pop-Location
}
