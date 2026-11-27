$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Import-Module (Join-Path $PSScriptRoot 'CareLoop.TestEnvironment.psm1') -Force

$python = Join-Path $env:USERPROFILE 'venvs\careloop_clean\Scripts\python.exe'
$credentialPath = Join-Path $env:USERPROFILE 'CareLoopMySQLTest\root-admin.clixml'
$dataPath = Join-Path $env:USERPROFILE 'CareLoopMySQLTest\Data'
$pidPath = Join-Path $dataPath 'careloop-test.pid'
$mysqldPath = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe'

if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $credentialPath)) {
    throw 'The clean Python environment or protected test-admin credential file is missing.'
}
$listeners = @(Get-CareLoopTcpListener -Port 3307)
if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1' -or
    -not (Test-Path -LiteralPath $pidPath)) {
    throw 'No verified 127.0.0.1:3307 test listener is available; no database connection was attempted.'
}
$pidText = (Get-Content -LiteralPath $pidPath -Raw).Trim()
if ($pidText -notmatch '^\d+$' -or [int]$pidText -ne $listeners[0].OwningProcess) {
    throw 'The test listener does not match the dedicated PID file; no database connection was attempted.'
}
$process = Get-Process -Id ([int]$pidText) -ErrorAction Stop
if ($process.ProcessName -ne 'mysqld' -or $process.Path -ne $mysqldPath) {
    throw 'The listener process is not the expected isolated MySQL binary.'
}

$credential = Import-Clixml -LiteralPath $credentialPath
if (-not ($credential -is [System.Management.Automation.PSCredential])) {
    throw 'The protected credential file did not contain a Windows credential object.'
}

$env:CARELOOP_TEST_DB_GUARD = '1'
$env:CARELOOP_TEST_DB_GUARD = '1'
$env:DB_HOST = '127.0.0.1'
$env:DB_PORT = '3307'
$env:DB_NAME = 'careloop_repair_test'
$env:DB_USER = $credential.UserName
$env:DB_PASSWORD = $credential.GetNetworkCredential().Password
$env:PYTHON_DOTENV_DISABLED = '1'
if ($env:CARELOOP_TEST_DB_GUARD -ne '1' -or $env:DB_HOST -ne '127.0.0.1' -or
    $env:DB_PORT -ne '3307' -or $env:DB_NAME -ne 'careloop_repair_test' -or
    $env:PYTHON_DOTENV_DISABLED -ne '1') {
    throw 'The fail-closed test database environment did not match its exact target.'
}

Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    & $python scripts\apply_careloop_raw_sensor_migration.py
    if ($LASTEXITCODE -ne 0) {
        throw 'The guarded additive migration did not complete.'
    }
} finally {
    Pop-Location
    foreach ($name in @('CARELOOP_TEST_DB_GUARD', 'DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD', 'PYTHON_DOTENV_DISABLED')) {
        Remove-Item -Path "Env:$name" -ErrorAction SilentlyContinue
    }
}
