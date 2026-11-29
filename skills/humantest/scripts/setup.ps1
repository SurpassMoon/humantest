[CmdletBinding()]
param(
    [string]$RepoRoot
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

$repo = Resolve-HumantestRepo -Hint $RepoRoot
$paths = Get-HumantestPaths -Repo $repo
Write-Host "Repo: $repo"

if (-not (Test-Path $paths.Python)) {
    Write-Host 'Creating .venv ...'
    Push-Location $repo
    try { & python -m venv .venv } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw 'python -m venv 执行失败' }
}

Write-Host 'Installing humantest and test dependencies ...'
Push-Location $repo
try {
    & $paths.Python -m pip install --disable-pip-version-check -q -e '.[test]'
} finally {
    Pop-Location
}
if ($LASTEXITCODE -ne 0) { throw 'pip install -e .[test] 执行失败' }

& $paths.Python (Join-Path $PSScriptRoot 'check_browser.py') 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing Chromium ...'
    & $paths.Python -m playwright install chromium
    if ($LASTEXITCODE -ne 0) { throw 'playwright install chromium 执行失败' }
    & $paths.Python (Join-Path $PSScriptRoot 'check_browser.py') | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Chromium 安装后仍无法启动' }
}

Write-Host 'Environment ready.'
