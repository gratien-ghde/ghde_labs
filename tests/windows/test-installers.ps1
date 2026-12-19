#requires -Version 5.1
# Lightweight Windows test: syntax checks + simulated role orchestration.
# Never contacts pip, winget, Docker, or modifies the real .venv/runtime.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
function Assert-Test([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "FAIL: $Message" }
}
foreach ($relative in @('install-designer.ps1','install-trainer.ps1','scripts\windows\install-common.ps1')) {
    $tokens = $null
    $errors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $root $relative), [ref]$tokens, [ref]$errors)
    Assert-Test ($errors.Count -eq 0) ("Syntaxe de $relative : " + ($errors -join '; '))
}
# Test validation helpers without executing any external application.
. (Join-Path $root 'scripts\windows\install-common.ps1')
Assert-GhdeRoot -Root $root
Assert-GhdeLabIds -Root $root -LabIds @('GHDE-APPSEC-001','GHDE-OT-001')
$rejected = $false
try { Assert-GhdeLabIds -Root $root -LabIds @('../invalid') } catch { $rejected = $true }
Assert-Test $rejected 'Identifiant invalide refuse'
$rejected = $false
try { Initialize-GhdeVenv -Root $root -PythonVersion '3.13' -PythonExe 'other.exe' } catch { $rejected = $true }
Assert-Test $rejected 'Interpreteurs concurrents refuses'
$rejected = $false
try { Install-GhdePackage -Python 'never-run.exe' -Proxy 'http://example.test' -Wheelhouse 'never-run' } catch { $rejected = $true }
Assert-Test $rejected 'Proxy et Wheelhouse exclusifs'

$temp = Join-Path ([IO.Path]::GetTempPath()) ('ghde-install-test-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path (Join-Path $temp 'scripts\windows') -Force | Out-Null
try {
    # Demonstrate refusal to overwrite a broken venv (the sentinel must survive).
    New-Item -ItemType Directory -Path (Join-Path $temp '.venv') | Out-Null
    $sentinel = Join-Path $temp '.venv\preserve.txt'
    Set-Content -LiteralPath $sentinel -Value 'preserve'
    $rejected = $false
    try { Initialize-GhdeVenv -Root $temp } catch { $rejected = $true }
    Assert-Test ($rejected -and (Test-Path -LiteralPath $sentinel)) 'Venv invalide conserve'
    Copy-Item (Join-Path $root 'install-designer.ps1') $temp
    Copy-Item (Join-Path $root 'install-trainer.ps1') $temp
    # Stub the shared layer only in the temporary copy to verify orchestration.
    $mock = @'
function Record-Mock([string]$Value) { Add-Content -LiteralPath '__CALLS_LOG__' -Value $Value }
function Assert-GhdeRoot { param($Root) Record-Mock 'root' }
function Assert-GhdeLabIds { param($Root,$LabIds) Record-Mock 'ids' }
function Assert-GhdeDocker { Record-Mock 'docker' }
function Initialize-GhdeVenv { param($Root,$PythonVersion,$PythonExe) Record-Mock ('venv:'+ $PythonVersion); return 'fake-python.exe' }
function Install-GhdePackage { param($Python,[switch]$Developer,$Proxy,$Wheelhouse) Record-Mock ('dev:'+ $Developer.IsPresent) }
function Prepare-GhdeLabs { param($Python,$LabIds) Record-Mock ('prepare:'+ ($LabIds -join ',')) }
function Build-GhdeLabs { param($Python,$LabIds) Record-Mock ('build:'+ ($LabIds -join ',')) }
function Get-GhdeApplication { param($Name) if ($Name -in @('pandoc.exe','dot.exe','node.exe')) { return 'fake-tool.exe' }; return $null }
function Invoke-GhdeNative { param($Executable,$Arguments,$Step) Record-Mock ('native:'+ ($Arguments -join ' ')) }
'@
    $log = Join-Path $temp 'calls.log'
    Set-Content -LiteralPath (Join-Path $temp 'scripts\windows\install-common.ps1') -Value ($mock.Replace('__CALLS_LOG__', $log.Replace("'", "''"))) -Encoding ASCII
    & (Join-Path $temp 'install-trainer.ps1') -PythonVersion '3.15' -PrepareLabs GHDE-APPSEC-001
    $calls = @(Get-Content -LiteralPath $log)
    Assert-Test ('docker' -in $calls) 'Trainer verifie Docker'
    Assert-Test ('venv:3.15' -in $calls) 'Version Python transmise'
    Assert-Test ('dev:False' -in $calls) 'Trainer sans extras de tests'
    Assert-Test ('prepare:GHDE-APPSEC-001' -in $calls) 'Trainer prepare le lab demande'
    Assert-Test (-not ($calls -match '^build:|^native:')) 'Trainer ne build pas explicitement et ne lance aucun test'
    Clear-Content -LiteralPath $log
    & (Join-Path $temp 'install-designer.ps1') -BuildLabs GHDE-OT-001 -PrepareLabs GHDE-APPSEC-001 -RegenerateDiagrams
    $calls = @(Get-Content -LiteralPath $log)
    Assert-Test ('dev:True' -in $calls) 'Designer extras de tests'
    Assert-Test ('build:GHDE-OT-001' -in $calls) 'Designer construit lab explicite'
    Assert-Test ('prepare:GHDE-APPSEC-001' -in $calls) 'Designer prepare lab explicite'
    Assert-Test ('native:-m unittest discover -s tests/unit -v' -in $calls) 'Designer tests Python'
    Assert-Test ('native:tests/js/test_messaging.cjs' -in $calls) 'Designer tests JS'
    Assert-Test ('native:scripts/build-docs.py --diagrams' -in $calls) 'Designer documentation'
    Clear-Content -LiteralPath $log
    & (Join-Path $temp 'install-designer.ps1') -SkipDockerCheck -SkipTests
    $calls = @(Get-Content -LiteralPath $log)
    Assert-Test (-not ('docker' -in $calls)) 'Skip Docker respecte'
    Assert-Test (-not ($calls -match '^native:')) 'Skip Tests respecte'
    $rejected = $false
    try { & (Join-Path $temp 'install-trainer.ps1') -SkipDockerCheck -PrepareLabs GHDE-APPSEC-001 } catch { $rejected = $true }
    Assert-Test $rejected 'Combinaison Docker incoherente refusee'
    Write-Host 'PASS: syntaxe, validation et orchestration simulee des deux installateurs.' -ForegroundColor Green
} finally {
    # Only the unique disposable directory created above.
    Remove-Item -LiteralPath $temp -Recurse -Force
}
