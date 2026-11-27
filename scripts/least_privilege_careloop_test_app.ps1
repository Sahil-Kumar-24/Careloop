$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Import-Module (Join-Path $PSScriptRoot 'CareLoop.TestEnvironment.psm1') -Force

$python = Join-Path $env:USERPROFILE 'venvs\careloop_clean\Scripts\python.exe'
$adminPath = Join-Path $env:USERPROFILE 'CareLoopMySQLTest\root-admin.clixml'
$appPath = Join-Path $env:USERPROFILE 'CareLoopMySQLTest\app-credential.clixml'
$dataPath = Join-Path $env:USERPROFILE 'CareLoopMySQLTest\Data'
$pidPath = Join-Path $dataPath 'careloop-test.pid'
$mysqldPath = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe'

if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $adminPath) -or
    -not (Test-Path -LiteralPath $appPath)) {
    throw 'The clean Python environment or protected test credential files are missing.'
}
$listeners = @(Get-CareLoopTcpListener -Port 3307)
if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1' -or
    -not (Test-Path -LiteralPath $pidPath)) {
    throw 'The exact isolated 127.0.0.1:3307 listener is unavailable.'
}
$pidText = (Get-Content -LiteralPath $pidPath -Raw).Trim()
if ($pidText -notmatch '^\d+$' -or [int]$pidText -ne $listeners[0].OwningProcess) {
    throw 'The 3307 listener does not match the dedicated PID file.'
}
$process = Get-Process -Id ([int]$pidText) -ErrorAction Stop
if ($process.ProcessName -ne 'mysqld' -or $process.Path -ne $mysqldPath) {
    throw 'The target listener is not the expected isolated MySQL executable.'
}

$admin = Import-Clixml -LiteralPath $adminPath
$app = Import-Clixml -LiteralPath $appPath
if (-not ($admin -is [System.Management.Automation.PSCredential]) -or
    -not ($app -is [System.Management.Automation.PSCredential])) {
    throw 'Protected test credential files must contain Windows credential objects.'
}

$env:CARELOOP_TEST_DB_GUARD = '1'
$env:DB_HOST = '127.0.0.1'
$env:DB_PORT = '3307'
$env:DB_NAME = 'careloop_repair_test'
$env:DB_USER = $admin.UserName
$env:DB_PASSWORD = $admin.GetNetworkCredential().Password
$env:CARELOOP_APP_DB_USER = $app.UserName
$env:CARELOOP_APP_DB_PASSWORD = $app.GetNetworkCredential().Password
$env:PYTHON_DOTENV_DISABLED = '1'

Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    & $python scripts\least_privilege_careloop_test_app.py
    if ($LASTEXITCODE -ne 0) {
        throw 'Least-privilege app grant setup did not complete.'
    }
} finally {
    Pop-Location
    foreach ($name in @('CARELOOP_TEST_DB_GUARD', 'DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD', 'CARELOOP_APP_DB_USER', 'CARELOOP_APP_DB_PASSWORD', 'PYTHON_DOTENV_DISABLED')) {
        Remove-Item -Path "Env:$name" -ErrorAction SilentlyContinue
    }
}
