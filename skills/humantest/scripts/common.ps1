# Shared helpers for the humantest skill scripts.

$HumantestSkillScripts = $PSScriptRoot

function Resolve-HumantestRepo {
    param([string]$Hint)

    if ($Hint) {
        if (Test-Path (Join-Path $Hint 'pyproject.toml')) { return (Resolve-Path $Hint).Path }
        throw "指定的目录里没有 pyproject.toml: $Hint"
    }
    if ($env:HUMANTEST_HOME) {
        if (Test-Path (Join-Path $env:HUMANTEST_HOME 'pyproject.toml')) {
            return (Resolve-Path $env:HUMANTEST_HOME).Path
        }
        throw "HUMANTEST_HOME 指向的目录里没有 pyproject.toml: $($env:HUMANTEST_HOME)"
    }
    $default = 'C:\Users\Administrator.DESKTOP-42SPS5B\Documents\project\humanqa'
    if (Test-Path (Join-Path $default 'pyproject.toml')) { return $default }
    $cwd = (Get-Location).Path
    $manifest = Join-Path $cwd 'pyproject.toml'
    if (Test-Path $manifest) {
        if ((Get-Content $manifest -Raw) -match '(?m)^\s*name\s*=\s*"humantest"') { return $cwd }
    }
    throw "找不到 humantest 仓库。请设置 HUMANTEST_HOME，或传入 -RepoRoot。"
}

function Get-HumantestPaths {
    param([Parameter(Mandatory)][string]$Repo)

    $venv = Join-Path $Repo '.venv'
    $python = Join-Path $venv 'Scripts\python.exe'
    $exe = Join-Path $venv 'Scripts\humantest.exe'
    if (-not (Test-Path $exe)) { $exe = Join-Path $venv 'Scripts\humantest.cmd' }
    [pscustomobject]@{ Repo = $Repo; Venv = $venv; Python = $python; Exe = $exe }
}

function Test-IsLocalTarget {
    param([Parameter(Mandatory)][uri]$Uri)

    if ($Uri.IsLoopback) { return $true }
    $hostName = $Uri.Host.ToLowerInvariant()
    return $hostName -in @('localhost', 'host.docker.internal') -or
        $hostName.EndsWith('.localhost') -or $hostName.EndsWith('.test') -or
        $hostName.EndsWith('.local')
}

function Ensure-HumantestEnvironment {
    param([Parameter(Mandatory)][string]$Repo)

    $paths = Get-HumantestPaths -Repo $Repo
    if (-not (Test-Path $paths.Python) -or -not (Test-Path $paths.Exe)) {
        & (Join-Path $HumantestSkillScripts 'setup.ps1') -RepoRoot $Repo | Out-Null
        $paths = Get-HumantestPaths -Repo $Repo
    }
    return $paths
}
