[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Import-Module (Join-Path $PSScriptRoot 'CareLoop.TestEnvironment.psm1') -Force

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $env:USERPROFILE 'venvs\careloop_clean\Scripts\python.exe'
$venvConfigPath = Join-Path $env:USERPROFILE 'venvs\careloop_clean\pyvenv.cfg'
$mysqlData = Join-Path $env:USERPROFILE 'CareLoopMySQLTest\Data'
$mysqlPidPath = Join-Path $mysqlData 'careloop-test.pid'
$mysqlBinary = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe'
$appCredentialPath = Join-Path $env:USERPROFILE 'CareLoopMySQLTest\app-credential.clixml'
$demoCredentialPath = Join-Path $projectRoot '.careloop-local\demo-logins.clixml'

foreach ($path in @($python, $venvConfigPath, $appCredentialPath, $demoCredentialPath)) {
    if (-not (Test-Path -LiteralPath $path)) { throw 'A required interpreter/configuration/credential file is missing.' }
}
$mysqlListeners = @(Get-CareLoopTcpListener -Port 3307)
if ($mysqlListeners.Count -ne 1 -or $mysqlListeners[0].LocalAddress -ne '127.0.0.1' -or
    -not (Test-Path -LiteralPath $mysqlPidPath)) {
    throw 'The isolated MySQL listener is not verified; no API request or DB connection was attempted.'
}
$mysqlPid = (Get-Content -LiteralPath $mysqlPidPath -Raw).Trim()
if ($mysqlPid -notmatch '^\d+$' -or [int]$mysqlPid -ne $mysqlListeners[0].OwningProcess) {
    throw 'The MySQL listener does not match the dedicated PID file; no API request or DB connection was attempted.'
}
$mysqlProcess = Get-Process -Id ([int]$mysqlPid) -ErrorAction Stop
if ($mysqlProcess.ProcessName -ne 'mysqld' -or $mysqlProcess.Path -ne $mysqlBinary) {
    throw 'The 3307 listener is not the dedicated test MySQL executable.'
}

$apiListeners = @(Get-CareLoopTcpListener -Port 8000)
if ($apiListeners.Count -ne 1 -or $apiListeners[0].LocalAddress -ne '127.0.0.1') {
    throw 'The backend must have exactly one loopback-only listener on port 8000.'
}
$venvHome = $null
foreach ($line in Get-Content -LiteralPath $venvConfigPath) {
    if ($line -match '^home\s*=\s*(.+)$') { $venvHome = $matches[1].Trim(); break }
}
if (-not $venvHome) { throw 'The clean Python base interpreter could not be verified.' }
$expectedBasePython = Join-Path $venvHome 'python.exe'
$apiProcess = Get-Process -Id $apiListeners[0].OwningProcess -ErrorAction Stop
if ($apiProcess.ProcessName -notin @('python', 'pythonw') -or
    [IO.Path]::GetFullPath($apiProcess.Path) -ine [IO.Path]::GetFullPath($expectedBasePython)) {
    throw 'The backend listener is not owned by the base interpreter recorded for the clean virtual environment.'
}

$appCredential = Import-Clixml -LiteralPath $appCredentialPath
$demoCredentials = Import-Clixml -LiteralPath $demoCredentialPath
if ($appCredential -isnot [System.Management.Automation.PSCredential] -or
    $demoCredentials -isnot [System.Collections.IDictionary]) {
    throw 'Protected credentials have an unexpected format.'
}
$doctorEmail = 'demo.doctor@careloop.invalid'
$nurseEmail = 'demo.nurse@careloop.invalid'
foreach ($email in @($doctorEmail, $nurseEmail)) {
    if ($demoCredentials[$email] -isnot [System.Management.Automation.PSCredential] -or
        $demoCredentials[$email].UserName -cne $email) {
        throw 'Protected synthetic staff login data is incomplete.'
    }
}

$env:CARELOOP_TEST_DB_GUARD = '1'
$env:DB_HOST = '127.0.0.1'
$env:DB_PORT = '3307'
$env:DB_NAME = 'careloop_repair_test'
$env:DB_USER = $appCredential.UserName
$env:DB_PASSWORD = $appCredential.GetNetworkCredential().Password
$env:PYTHON_DOTENV_DISABLED = '1'
$env:CARELOOP_DISABLE_SCHEDULER = '1'
$env:CARELOOP_DEMO_DOCTOR_PASSWORD = $demoCredentials[$doctorEmail].GetNetworkCredential().Password
$env:CARELOOP_DEMO_NURSE_PASSWORD = $demoCredentials[$nurseEmail].GetNetworkCredential().Password

try {
    if ($env:CARELOOP_TEST_DB_GUARD -cne '1' -or $env:DB_HOST -cne '127.0.0.1' -or
        $env:DB_PORT -cne '3307' -or $env:DB_NAME -cne 'careloop_repair_test' -or
        $env:PYTHON_DOTENV_DISABLED -cne '1' -or $env:CARELOOP_DISABLE_SCHEDULER -cne '1') {
        throw 'The exact guarded process target did not validate.'
    }
    Push-Location $projectRoot
    try {
        & $python -m scripts.test_careloop_flag_lifecycle
        if ($LASTEXITCODE -ne 0) { throw 'The flag lifecycle API integration did not complete cleanly.' }
    } finally {
        Pop-Location
    }
} finally {
    foreach ($name in @(
        'CARELOOP_TEST_DB_GUARD', 'DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD',
        'PYTHON_DOTENV_DISABLED', 'CARELOOP_DISABLE_SCHEDULER',
        'CARELOOP_DEMO_DOCTOR_PASSWORD', 'CARELOOP_DEMO_NURSE_PASSWORD'
    )) { Remove-Item -Path "Env:$name" -ErrorAction SilentlyContinue }
}
