#requires -Version 5.1
# Shared Windows bootstrap. Dot-source from the two root installation scripts.
# No runtime data, Docker resources, deployment profiles or system policies are modified.

function Invoke-GhdeNative {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory=$true)][string]$Executable,
        [Parameter(Mandatory=$true)][string[]]$Arguments,
        [Parameter(Mandatory=$true)][string]$Step
    )
    Write-Host "[GHDE] $Step" -ForegroundColor Cyan
    & $Executable @Arguments | Out-Host
    $code = $LASTEXITCODE
    if ($code -ne 0) { throw "$Step a echoue (code $code)." }
}

function Get-GhdeApplication {
    param([Parameter(Mandatory=$true)][string]$Name)
    $found = Get-Command -Name $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($found) { return $found.Source }
    return $null
}

function Assert-GhdeRoot {
    param([Parameter(Mandatory=$true)][string]$Root)
    foreach ($item in @('pyproject.toml','src\ghde_labs','labs','schemas','config')) {
        if (-not (Test-Path -LiteralPath (Join-Path $Root $item))) {
            throw "Projet GHDE-Labs incomplet : $item est absent."
        }
    }
}

function Assert-GhdePython {
    param([string]$Executable, [string[]]$Prefix = @(), [string]$RequestedVersion = '', [switch]$RequireVenv)
    $probe = "import sys; print(str(sys.version_info.major)+'.'+str(sys.version_info.minor)); sys.exit(0 if sys.version_info >= (3,10) else 1)"
    $version = & $Executable @Prefix -c $probe
    if ($LASTEXITCODE -ne 0 -or -not $version) {
        throw 'Python 3.10 ou superieur est requis. Verifiez votre installation (py -0p).'
    }
    $version = ([string]($version | Select-Object -Last 1)).Trim()
    if ($RequestedVersion -and $version -ne $RequestedVersion) {
        throw "Python $RequestedVersion demande, mais Python $version detecte. Choisissez un autre interpreteur ou sauvegardez/recreez .venv explicitement."
    }
    if ($RequireVenv) {
        & $Executable -c 'import sys; sys.exit(0 if sys.prefix != sys.base_prefix else 1)'
        if ($LASTEXITCODE -ne 0) { throw 'Le Python detecte dans .venv ne fonctionne pas comme environnement virtuel.' }
    }
    Write-Host "[GHDE] Python $version" -ForegroundColor Green
}

function Initialize-GhdeVenv {
    param([string]$Root, [string]$PythonVersion = '', [string]$PythonExe = '')
    if ($PythonVersion -and $PythonExe) { throw 'Utilisez -PythonVersion ou -PythonExe, pas les deux.' }
    $venv = Join-Path $Root '.venv'
    $python = Join-Path $venv 'Scripts\python.exe'
    if (Test-Path -LiteralPath $venv) {
        if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
            throw '.venv existe mais est incomplet. Sauvegardez/renommez-le manuellement puis relancez. Il ne sera pas supprime automatiquement.'
        }
        Write-Host '[GHDE] Environnement virtuel existant conserve.'
        Assert-GhdePython -Executable $python -RequestedVersion $PythonVersion -RequireVenv
        if ($PythonExe) { Write-Warning '-PythonExe ne sert que lors de la creation de .venv ; environnement existant conserve.' }
        return $python
    }
    $prefix = @()
    if ($PythonExe) {
        if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) { throw 'Chemin -PythonExe introuvable.' }
        $launcher = (Resolve-Path -LiteralPath $PythonExe).Path
    } else {
        $launcher = Get-GhdeApplication -Name 'py.exe'
        if ($launcher -and $PythonVersion) { $prefix = @("-$PythonVersion") }
        if (-not $launcher -and -not $PythonVersion) { $launcher = Get-GhdeApplication -Name 'python.exe' }
        if (-not $launcher) { throw 'Installez Python 3.10+ et le lanceur py, ou utilisez -PythonExe avec le chemin complet.' }
    }
    Assert-GhdePython -Executable $launcher -Prefix $prefix -RequestedVersion $PythonVersion
    Invoke-GhdeNative -Executable $launcher -Arguments ($prefix + @('-m','venv',$venv)) -Step 'Creation de .venv'
    Assert-GhdePython -Executable $python -RequestedVersion $PythonVersion -RequireVenv
    return $python
}

function Install-GhdePackage {
    param([string]$Python, [switch]$Developer, [string]$Proxy = '', [string]$Wheelhouse = '')
    if ($Proxy -and $Wheelhouse) { throw '-Proxy et -Wheelhouse ne doivent pas etre combines.' }
    $target = if ($Developer) { '.[test]' } else { '.' }
    $pipArgs = @('-m','pip','install','-e',$target)
    if ($Proxy) { $pipArgs += @('--proxy',$Proxy) }
    if ($Wheelhouse) {
        if (-not (Test-Path -LiteralPath $Wheelhouse -PathType Container)) { throw 'Dossier -Wheelhouse introuvable.' }
        $packages = (Resolve-Path -LiteralPath $Wheelhouse).Path
        $pipArgs += @('--no-index','--find-links',$packages)
    }
    Invoke-GhdeNative -Executable $Python -Arguments $pipArgs -Step 'Installation des dependances Python'
    Invoke-GhdeNative -Executable $Python -Arguments @('-m','pip','check') -Step 'Verification des dependances'
    Invoke-GhdeNative -Executable $Python -Arguments @('-m','ghde_labs','catalog','list') -Step 'Validation du catalogue'
}

function Assert-GhdeDocker {
    $docker = Get-GhdeApplication -Name 'docker.exe'
    if (-not $docker) { throw 'Docker introuvable. Installez Docker Desktop (mode conteneurs Linux), puis relancez.' }
    Invoke-GhdeNative -Executable $docker -Arguments @('version') -Step 'Verification Docker (daemon demarre)'
    Invoke-GhdeNative -Executable $docker -Arguments @('compose','version') -Step 'Verification Docker Compose v2'
    $osType = & $docker info --format '{{.OSType}}'
    if ($LASTEXITCODE -ne 0 -or ([string]($osType | Select-Object -Last 1)).Trim() -ne 'linux') {
        throw 'Un moteur Docker Linux est requis. Verifiez le contexte Docker actif.'
    }
}

function Prepare-GhdeLabs {
    param([string]$Python, [string[]]$LabIds = @())
    foreach ($labId in ($LabIds | Select-Object -Unique)) {
        Invoke-GhdeNative -Executable $Python -Arguments @('-m','ghde_labs','lab','prepare',$labId) -Step "Preparation $labId (images manquantes uniquement)"
    }
}

function Build-GhdeLabs {
    param([string]$Python, [string[]]$LabIds = @())
    foreach ($labId in ($LabIds | Select-Object -Unique)) {
        Invoke-GhdeNative -Executable $Python -Arguments @('-m','ghde_labs','lab','build',$labId) -Step "Construction des images $labId"
    }
}

function Assert-GhdeLabIds {
    param([string]$Root,[string[]]$LabIds = @())
    foreach ($labId in $LabIds) {
        if ($labId -cnotmatch '^GHDE-[A-Z0-9]+-[0-9]{3}$' -or
            -not (Test-Path -LiteralPath (Join-Path $Root "labs\$labId\lab.yaml") -PathType Leaf)) {
            throw "Lab inconnu ou invalide : $labId"
        }
    }
}
