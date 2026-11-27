[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Import-Module (Join-Path $PSScriptRoot 'CareLoop.TestEnvironment.psm1') -Force

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $env:USERPROFILE 'venvs\careloop_clean\Scripts\python.exe'
$appCredentialPath = Join-Path $env:USERPROFILE 'CareLoopMySQLTest\app-credential.clixml'
$demoCredentialPath = Join-Path $projectRoot '.careloop-local\demo-logins.clixml'
$dataPath = Join-Path $env:USERPROFILE 'CareLoopMySQLTest\Data'
$pidPath = Join-Path $dataPath 'careloop-test.pid'
$mysqldPath = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe'
$expectedAccounts = @(
    'demo.caregiver@careloop.invalid',
    'demo.doctor@careloop.invalid',
    'demo.nurse@careloop.invalid',
    'demo.patient@careloop.invalid'
)

if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $appCredentialPath)) {
    throw 'The clean Python environment or protected test application credential is missing.'
}

$listeners = @(Get-CareLoopTcpListener -Port 3307)
if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1' -or
    -not (Test-Path -LiteralPath $pidPath)) {
    throw 'The exact isolated 127.0.0.1:3307 listener is unavailable.'
}
$pidText = (Get-Content -LiteralPath $pidPath -Raw).Trim()
if ($pidText -notmatch '^\d+$' -or [int]$pidText -ne $listeners[0].OwningProcess) {
    throw 'The 3307 listener does not match the dedicated MySQL PID file.'
}
$serverProcess = Get-Process -Id ([int]$pidText) -ErrorAction Stop
if ($serverProcess.ProcessName -ne 'mysqld' -or $serverProcess.Path -ne $mysqldPath) {
    throw 'The 3307 listener is not the expected isolated MySQL executable.'
}

$appCredential = Import-Clixml -LiteralPath $appCredentialPath
if (-not ($appCredential -is [System.Management.Automation.PSCredential])) {
    throw 'The protected app credential file is invalid.'
}

if (Test-Path -LiteralPath $demoCredentialPath) {
    $demoCredentials = Import-Clixml -LiteralPath $demoCredentialPath
    $actualAccounts = @($demoCredentials.Keys)
    if ($demoCredentials -isnot [System.Collections.IDictionary] -or
        @($actualAccounts | Where-Object { $expectedAccounts -cnotcontains $_ }).Count -ne 0) {
        throw 'The protected demo login file has unexpected account entries; no database work was attempted.'
    }
    $credentialsChanged = $false
    foreach ($email in $expectedAccounts) {
        if ($actualAccounts -cnotcontains $email) {
            $randomBytes = New-Object byte[] 32
            $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
            try { $random.GetBytes($randomBytes) } finally { $random.Dispose() }
            $password = [Convert]::ToBase64String($randomBytes)
            [Array]::Clear($randomBytes, 0, $randomBytes.Length)
            $demoCredentials[$email] = [System.Management.Automation.PSCredential]::new(
                $email, (ConvertTo-SecureString -String $password -AsPlainText -Force)
            )
            $password = $null
            $credentialsChanged = $true
        }
        if ($demoCredentials[$email] -isnot [System.Management.Automation.PSCredential] -or
            $demoCredentials[$email].UserName -cne $email -or
            [string]::IsNullOrWhiteSpace($demoCredentials[$email].GetNetworkCredential().Password)) {
            throw 'The protected demo login file is invalid; no database work was attempted.'
        }
    }
    if ($credentialsChanged) {
        $temporaryCredentialPath = "$demoCredentialPath.$PID.tmp"
        try {
            Export-Clixml -InputObject $demoCredentials -LiteralPath $temporaryCredentialPath
            Move-Item -LiteralPath $temporaryCredentialPath -Destination $demoCredentialPath -Force
        } finally {
            if (Test-Path -LiteralPath $temporaryCredentialPath) {
                Remove-Item -LiteralPath $temporaryCredentialPath -Force
            }
        }
    }
} else {
    $demoCredentials = [ordered]@{}
    foreach ($email in $expectedAccounts) {
        $randomBytes = New-Object byte[] 32
        $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try { $random.GetBytes($randomBytes) } finally { $random.Dispose() }
        $password = [Convert]::ToBase64String($randomBytes)
        [Array]::Clear($randomBytes, 0, $randomBytes.Length)
        $securePassword = ConvertTo-SecureString -String $password -AsPlainText -Force
        $demoCredentials[$email] = [System.Management.Automation.PSCredential]::new($email, $securePassword)
        $password = $null
        $securePassword = $null
    }
    $credentialDirectory = Split-Path -Parent $demoCredentialPath
    if (-not (Test-Path -LiteralPath $credentialDirectory)) {
        New-Item -ItemType Directory -Path $credentialDirectory | Out-Null
    }
    Export-Clixml -InputObject $demoCredentials -LiteralPath $demoCredentialPath
}

$env:CARELOOP_TEST_DB_GUARD = '1'
$env:DB_HOST = '127.0.0.1'
$env:DB_PORT = '3307'
$env:DB_NAME = 'careloop_repair_test'
$env:DB_USER = $appCredential.UserName
$env:DB_PASSWORD = $appCredential.GetNetworkCredential().Password
$env:PYTHON_DOTENV_DISABLED = '1'
foreach ($entry in @(
    @{ Name = 'CARELOOP_DEMO_PATIENT_PASSWORD'; Email = 'demo.patient@careloop.invalid' },
    @{ Name = 'CARELOOP_DEMO_DOCTOR_PASSWORD'; Email = 'demo.doctor@careloop.invalid' },
    @{ Name = 'CARELOOP_DEMO_NURSE_PASSWORD'; Email = 'demo.nurse@careloop.invalid' }
)) {
    [Environment]::SetEnvironmentVariable(
        $entry.Name,
        $demoCredentials[$entry.Email].GetNetworkCredential().Password,
        'Process'
    )
}

try {
    if ($env:CARELOOP_TEST_DB_GUARD -cne '1' -or $env:DB_HOST -cne '127.0.0.1' -or
        $env:DB_PORT -cne '3307' -or $env:DB_NAME -cne 'careloop_repair_test' -or
        $env:PYTHON_DOTENV_DISABLED -cne '1') {
        throw 'The guarded process environment failed exact target validation.'
    }
    Push-Location $projectRoot
    try {
        & $python -m scripts.seed_careloop_synthetic_accounts
        if ($LASTEXITCODE -ne 0) { throw 'Synthetic account setup did not complete.' }
        [Environment]::SetEnvironmentVariable(
            'CARELOOP_DEMO_CAREGIVER_PASSWORD',
            $demoCredentials['demo.caregiver@careloop.invalid'].GetNetworkCredential().Password,
            'Process'
        )
        & $python -m scripts.seed_careloop_synthetic_caregiver
        if ($LASTEXITCODE -ne 0) { throw 'Synthetic caregiver setup did not complete.' }
    } finally {
        Pop-Location
    }
    Write-Output 'Synthetic patient, Doctor and Nurse accounts are ready in the isolated test database.'
    Write-Output 'Run scripts\show_careloop_demo_logins.ps1 locally to display their protected demo credentials.'
} finally {
    foreach ($name in @(
        'CARELOOP_TEST_DB_GUARD', 'DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD',
        'PYTHON_DOTENV_DISABLED', 'CARELOOP_DEMO_PATIENT_PASSWORD', 'CARELOOP_DEMO_DOCTOR_PASSWORD',
        'CARELOOP_DEMO_NURSE_PASSWORD', 'CARELOOP_DEMO_CAREGIVER_PASSWORD'
    )) { Remove-Item -Path "Env:$name" -ErrorAction SilentlyContinue }
}
