# Starts the bundled demo shop, runs one case against it, then always stops the shop.
# Safe to run from an agent turn: the service is foreground-scoped and stopped before exit.

[CmdletBinding()]
param(
    [string]$Case = 'cases/login.yaml',
    [int]$Port = 0,
    [switch]$Headed,
    [string]$User = 'demo',
    [string]$Password = 'demo123',
    [string]$ActionsDir
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

$repo = Resolve-HumantestRepo
$paths = Ensure-HumantestEnvironment -Repo $repo
$reports = Join-Path $repo 'reports'
New-Item -ItemType Directory -Force -Path $reports | Out-Null

if ($Port -le 0) {
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $Port = $listener.LocalEndpoint.Port
    $listener.Stop()
}

$stdout = Join-Path $reports "demo-$Port.log"
$stderr = Join-Path $reports "demo-$Port.err.log"
$demo = Start-Process -FilePath $paths.Exe -ArgumentList @('demo', '--port', $Port) `
    -PassThru -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr

$code = 1
try {
    $base = "http://127.0.0.1:$Port/"
    $ready = $false
    for ($i = 0; $i -lt 50; $i++) {
        try {
            Invoke-WebRequest -Uri $base -UseBasicParsing -TimeoutSec 1 | Out-Null
            $ready = $true
            break
        } catch {
            Start-Sleep -Milliseconds 200
        }
    }
    if (-not $ready) { throw "demo 站点 10 秒内未就绪，查看 $stderr" }

    $env:QA_USER = $User
    $env:QA_PASS = $Password
    Write-Host "Demo: $base"

    $shell = (Get-Process -Id $PID).Path
    $forward = @{ Case = $Case; Url = $base; Fast = $true; Headed = $Headed }
    if ($ActionsDir) { $forward.ActionsDir = $ActionsDir }
    & $shell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'run-case.ps1') @forward
    $code = $LASTEXITCODE
} finally {
    if ($demo -and -not $demo.HasExited) {
        Stop-Process -Id $demo.Id -Force -ErrorAction SilentlyContinue
        $demo.WaitForExit(5000) | Out-Null
    }
}

exit $code
