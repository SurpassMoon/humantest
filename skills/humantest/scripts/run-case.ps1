[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Case,
    [Parameter(Mandatory)][string]$Url,
    [switch]$Fast,
    [switch]$Headed,
    [int]$TimeoutMs = 5000,
    [string]$ActionsDir,
    [string]$ReportsDir,
    [switch]$AllowNonLocal
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

$repo = Resolve-HumantestRepo
$uri = $null
if (-not [uri]::TryCreate($Url, [UriKind]::Absolute, [ref]$uri) -or $uri.Scheme -notin @('http', 'https')) {
    throw "-Url 必须是绝对的 http/https 地址: $Url"
}
if (-not (Test-IsLocalTarget -Uri $uri) -and -not $AllowNonLocal) {
    throw "目标不是本机地址 ($($uri.Host))。确认不是生产环境后，重跑并加上 -AllowNonLocal。"
}

$paths = Ensure-HumantestEnvironment -Repo $repo

if (-not $Case) { $Case = Join-Path $repo 'cases\login.yaml' }
if (-not (Test-Path $Case)) {
    $candidate = Join-Path $repo $Case
    if (Test-Path $candidate) { $Case = $candidate } else { throw "用例文件不存在: $Case" }
}
if (-not $ActionsDir) { $ActionsDir = Join-Path $repo 'actions' }
if (-not $ReportsDir) { $ReportsDir = Join-Path $repo 'reports' }
if (-not (Test-Path $ActionsDir)) { throw "动作目录不存在: $ActionsDir" }
New-Item -ItemType Directory -Force -Path $ReportsDir | Out-Null

$cliArgs = @(
    'run', $Case,
    '--url', $Url,
    '--timeout-ms', $TimeoutMs,
    '--actions-dir', $ActionsDir,
    '--reports-dir', $ReportsDir
)
if ($Fast) { $cliArgs += '--fast' }
if ($Headed) { $cliArgs += '--headed' }

& $paths.Exe @cliArgs
exit $LASTEXITCODE
