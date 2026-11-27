[CmdletBinding()]
param(
    [switch]$Continuous,
    [ValidateRange(1, 60)]
    [int]$Interval = 2
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $env:USERPROFILE 'venvs\careloop_clean\Scripts\python.exe'
$credentialPath = Join-Path $projectRoot '.careloop-local\raw-simulator-credential.clixml'
$api = 'http://127.0.0.1:8000'

if (-not (Test-Path -LiteralPath $python)) {
    throw 'The clean CareLoop Python environment is unavailable.'
}
if (-not (Test-Path -LiteralPath $credentialPath)) {
    throw 'The protected synthetic simulator credential is unavailable.'
}

$credential = Import-Clixml -LiteralPath $credentialPath
if ($credential -isnot [System.Management.Automation.PSCredential] -or
    $credential.UserName -notmatch '^CL-SIM-[A-Za-z0-9._:-]{1,52}$' -or
    [string]::IsNullOrWhiteSpace($credential.GetNetworkCredential().Password)) {
    throw 'The protected simulator credential is invalid.'
}

$health = Invoke-RestMethod -Uri "$api/health" -Method Get -TimeoutSec 10
if ($health.status -cne 'healthy' -or $health.database -cne 'careloop_repair_test') {
    throw 'Backend health did not confirm the isolated CareLoop test database.'
}

$env:CARELOOP_SIM_DEVICE_ID = $credential.UserName
$env:CARELOOP_SIM_DEVICE_KEY = $credential.GetNetworkCredential().Password
$env:PYTHON_DOTENV_DISABLED = '1'
try {
    Push-Location $projectRoot
    try {
        $arguments = @('device\simulator.py', '--device-id', $credential.UserName)
        if ($Continuous) {
            $arguments += @('--continuous', '--interval', [string]$Interval)
        }
        & $python @arguments
        if ($LASTEXITCODE -ne 0) {
            throw 'The raw simulator stopped with a nonzero exit code; credentials were not displayed.'
        }
    } finally {
        Pop-Location
    }
} finally {
    Remove-Item Env:CARELOOP_SIM_DEVICE_ID -ErrorAction SilentlyContinue
    Remove-Item Env:CARELOOP_SIM_DEVICE_KEY -ErrorAction SilentlyContinue
    Remove-Item Env:PYTHON_DOTENV_DISABLED -ErrorAction SilentlyContinue
    $credential = $null
}
