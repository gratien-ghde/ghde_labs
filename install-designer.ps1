#requires -Version 5.1
<#
.SYNOPSIS
Prepare the Windows environment for a GHDE-Labs designer.
.DESCRIPTION
Preserves existing .venv and runtime. Installs the project in editable mode with
test extras, checks the catalogue, Docker and unit tests. Optional explicit
image builds, image preparation, Pandoc installation and documentation generation.
.EXAMPLE
.\install-designer.ps1 -PythonVersion 3.13
.EXAMPLE
.\install-designer.ps1 -PythonVersion 3.15 -PrepareLabs GHDE-APPSEC-001 -GenerateDocumentation
#>
[CmdletBinding()]
param(
    [ValidatePattern('^\d+\.\d+$')][string]$PythonVersion,
    [string]$PythonExe,
    [string]$Proxy,
    [string]$Wheelhouse,
    [string[]]$PrepareLabs = @(),
    [string[]]$BuildLabs = @(),
    [switch]$SkipDockerCheck,
    [switch]$SkipTests,
    [switch]$InstallPandoc,
    [switch]$GenerateDocumentation,
    [switch]$RegenerateDiagrams
)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
$previousUtf8 = $env:PYTHONUTF8
$previousPath = $env:PATH
try {
    . (Join-Path $PSScriptRoot 'scripts\windows\install-common.ps1')
    Assert-GhdeRoot -Root $PSScriptRoot
    if ($SkipDockerCheck -and ($PrepareLabs.Count -or $BuildLabs.Count)) {
        throw 'Impossible de preparer/construire des images avec -SkipDockerCheck.'
    }
    if ($Proxy -and $Wheelhouse) { throw '-Proxy et -Wheelhouse ne doivent pas etre combines.' }
    Assert-GhdeLabIds -Root $PSScriptRoot -LabIds ($PrepareLabs + $BuildLabs)
    $env:PYTHONUTF8 = '1'
    if (-not $SkipDockerCheck) { Assert-GhdeDocker } else { Write-Warning 'Docker non verifie.' }
    $python = Initialize-GhdeVenv -Root $PSScriptRoot -PythonVersion $PythonVersion -PythonExe $PythonExe
    Install-GhdePackage -Python $python -Developer -Proxy $Proxy -Wheelhouse $Wheelhouse

    # Only explicit image operations. Never provision or destroy sessions.
    Build-GhdeLabs -Python $python -LabIds $BuildLabs
    Prepare-GhdeLabs -Python $python -LabIds $PrepareLabs

    if (-not $SkipTests) {
        Invoke-GhdeNative -Executable $python -Arguments @('-m','unittest','discover','-s','tests/unit','-v') -Step 'Tests unitaires Python'
        $node = Get-GhdeApplication -Name 'node.exe'
        if ($node) {
            Invoke-GhdeNative -Executable $node -Arguments @('tests/js/test_messaging.cjs') -Step 'Tests JavaScript'
        } else { Write-Warning 'Node.js absent : test JavaScript ignore (optionnel).' }
    } else { Write-Warning 'Tests ignores explicitement.' }

    if ($InstallPandoc -and -not (Get-GhdeApplication -Name 'pandoc.exe')) {
        $winget = Get-GhdeApplication -Name 'winget.exe'
        if (-not $winget) { throw 'Winget absent. Installez Pandoc depuis https://pandoc.org/installing.html.' }
        Invoke-GhdeNative -Executable $winget -Arguments @('install','--source','winget','--exact','--id','JohnMacFarlane.Pandoc','--accept-package-agreements','--accept-source-agreements') -Step 'Installation optionnelle de Pandoc'
        # Refresh the process PATH after an explicitly requested installer.
        $env:PATH = (@($env:PATH, [Environment]::GetEnvironmentVariable('Path','Machine'), [Environment]::GetEnvironmentVariable('Path','User')) | Where-Object { $_ }) -join ';'
    }
    if ($GenerateDocumentation -or $RegenerateDiagrams) {
        if (-not (Get-GhdeApplication -Name 'pandoc.exe')) {
            throw 'Pandoc introuvable. Installez-le, rouvrez PowerShell, puis relancez avec -GenerateDocumentation.'
        }
        $docArgs = @('scripts/build-docs.py')
        if ($RegenerateDiagrams) {
            if (-not (Get-GhdeApplication -Name 'dot.exe')) { throw 'Graphviz (dot) requis pour -RegenerateDiagrams.' }
            $docArgs += '--diagrams'
        }
        Invoke-GhdeNative -Executable $python -Arguments $docArgs -Step 'Generation des trois manuels HTML'
    } elseif (-not (Get-GhdeApplication -Name 'pandoc.exe')) {
        Write-Warning 'Pandoc absent (facultatif, seulement pour regenerer les manuels).'
    }
    Write-Host '[GHDE] Installation concepteur terminee pour les etapes demandees.' -ForegroundColor Green
    Write-Host 'Demarrage : .\start-dashboard.ps1 et .\start-participant-portal.ps1 dans deux consoles.'
    Write-Host 'Documentation : Start-Process .\docs\html\architecture.html'
} finally {
    $env:PYTHONUTF8 = $previousUtf8
    $env:PATH = $previousPath
    Pop-Location
}
