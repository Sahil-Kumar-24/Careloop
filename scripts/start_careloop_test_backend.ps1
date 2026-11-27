[CmdletBinding()]
param(
    [string]$ListenAddress = '127.0.0.1',
    [ValidateRange(1, 65535)]
    [int]$HttpPort = 8000
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Import-Module (Join-Path $PSScriptRoot 'CareLoop.TestEnvironment.psm1') -Force

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $env:USERPROFILE 'venvs\careloop_clean\Scripts\python.exe'
$credentialPath = Join-Path $env:USERPROFILE 'CareLoopMySQLTest\app-credential.clixml'
$mysqlData = Join-Path $env:USERPROFILE 'CareLoopMySQLTest\Data'
$mysqlPidPath = Join-Path $mysqlData 'careloop-test.pid'
$mysqldPath = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe'

$parsedAddress = $null
if (-not [System.Net.IPAddress]::TryParse($ListenAddress, [ref]$parsedAddress) -or
    $ListenAddress -in @('0.0.0.0', '::')) {
    throw 'Use one exact local IP address. Wildcard listen addresses are refused.'
}
if ($ListenAddress -ne '127.0.0.1') {
    $ipconfig = Join-Path $env:SystemRoot 'System32\ipconfig.exe'
    if (-not (Test-Path -LiteralPath $ipconfig)) {
        throw 'Could not verify the requested local network address.'
    }
    $localAddresses = @(& $ipconfig | ForEach-Object {
        if ($_ -match '^\s*IPv4 Address[^:]*:\s*([0-9.]+)') { $matches[1] }
    })
    if ($LASTEXITCODE -ne 0 -or $ListenAddress -notin $localAddresses) {
        throw 'The requested backend listen address is not assigned to this laptop.'
    }
}
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $credentialPath)) {
    throw 'The clean Python environment or DPAPI test credential file is missing.'
}

$mysqlListeners = @(Get-CareLoopTcpListener -Port 3307)
if ($mysqlListeners.Count -ne 1 -or $mysqlListeners[0].LocalAddress -ne '127.0.0.1' -or
    -not (Test-Path -LiteralPath $mysqlPidPath)) {
    throw 'The isolated MySQL listener is not verified. Run the test-MySQL preflight first.'
}
$mysqlPidText = (Get-Content -LiteralPath $mysqlPidPath -Raw).Trim()
if ($mysqlPidText -notmatch '^\d+$' -or [int]$mysqlPidText -ne $mysqlListeners[0].OwningProcess) {
    throw 'The MySQL 3307 listener does not match the dedicated PID file.'
}
$mysqlProcess = Get-Process -Id ([int]$mysqlPidText) -ErrorAction Stop
if ($mysqlProcess.ProcessName -ne 'mysqld' -or
    $mysqlProcess.Path -ne $mysqldPath -or
    $mysqlProcess.Id -eq 0) {
    throw 'The MySQL 3307 process identity is not the expected server executable.'
}

$httpListeners = @(Get-CareLoopTcpListener -Port $HttpPort | Where-Object { $_.LocalAddress -in @($ListenAddress, '0.0.0.0', '::') })
if ($httpListeners.Count -gt 0) {
    throw "HTTP port $HttpPort is already occupied on the requested address."
}

$credential = Import-Clixml -LiteralPath $credentialPath
if (-not ($credential -is [System.Management.Automation.PSCredential])) {
    throw 'The protected test credential file did not contain a Windows credential object.'
}

$env:CARELOOP_TEST_DB_GUARD = '1'
$env:DB_HOST = '127.0.0.1'
$env:DB_PORT = '3307'
$env:DB_NAME = 'careloop_repair_test'
$env:DB_USER = $credential.UserName
$env:DB_PASSWORD = $credential.GetNetworkCredential().Password
$env:PYTHON_DOTENV_DISABLED = '1'
$env:CARELOOP_DISABLE_SCHEDULER = '1'

$jwtBytes = New-Object byte[] 48
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($jwtBytes)
$rng.Dispose()
$env:JWT_SECRET = [Convert]::ToBase64String($jwtBytes)
[Array]::Clear($jwtBytes, 0, $jwtBytes.Length)

Push-Location $projectRoot
try {
    if ($env:CARELOOP_TEST_DB_GUARD -ne '1' -or $env:DB_HOST -ne '127.0.0.1' -or
        $env:DB_PORT -ne '3307' -or $env:DB_NAME -ne 'careloop_repair_test' -or
        $env:PYTHON_DOTENV_DISABLED -ne '1' -or $env:CARELOOP_DISABLE_SCHEDULER -ne '1') {
        throw 'The guarded process environment failed exact target validation.'
    }

    $probe = @'
from backend.app.db import get_conn
with get_conn():
    pass
print("Guarded test database identity verified.")
'@
    $probeEncoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($probe))
    $probeCommand = "import base64; exec(base64.b64decode('$probeEncoded'))"
    & $python -c $probeCommand
    if ($LASTEXITCODE -ne 0) {
        throw 'The guarded database identity preflight failed; backend was not started.'
    }

    Write-Output "Starting CareLoop with the scheduler disabled on $ListenAddress`:$HttpPort."
    & $python -m uvicorn backend.app.main:app --host $ListenAddress --port $HttpPort
} finally {
    Pop-Location
    foreach ($name in @('CARELOOP_TEST_DB_GUARD', 'DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD', 'PYTHON_DOTENV_DISABLED', 'CARELOOP_DISABLE_SCHEDULER', 'JWT_SECRET')) {
        Remove-Item -Path "Env:$name" -ErrorAction SilentlyContinue
    }
}
