[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Import-Module (Join-Path $PSScriptRoot 'CareLoop.TestEnvironment.psm1') -Force

$testRoot = 'C:\Users\sahil\CareLoopMySQLTest'
$configPath = Join-Path $testRoot 'my.ini'
$dataPath = Join-Path $testRoot 'Data'
$pidPath = Join-Path $dataPath 'careloop-test.pid'
$mysqldPath = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe'

foreach ($path in @($configPath, $dataPath, $mysqldPath, (Join-Path $dataPath 'mysql'), (Join-Path $dataPath 'careloop_repair_test'), (Join-Path $dataPath 'ibdata1'))) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw 'The existing dedicated MySQL config/data files are incomplete. No server was started.'
    }
}

$inServerSection = $false
$settings = @{}
foreach ($line in Get-Content -LiteralPath $configPath) {
    if ($line -match '^\s*\[([^\]]+)\]\s*$') {
        $inServerSection = $matches[1].Trim().ToLowerInvariant() -eq 'mysqld'
        continue
    }
    if (-not $inServerSection -or $line -match '^\s*[#;]' -or [string]::IsNullOrWhiteSpace($line)) {
        continue
    }
    if ($line -match '^\s*([^=\s]+)\s*=\s*(.*?)\s*$') {
        $settings[$matches[1].Trim().ToLowerInvariant()] = $matches[2].Trim().Trim('"').Replace('\', '/')
    } elseif ($line -match '^\s*([^\s]+)\s*$') {
        $settings[$matches[1].Trim().ToLowerInvariant()] = 'enabled'
    }
}

$expectedData = $dataPath.Replace('\', '/')
$expectedPid = $pidPath.Replace('\', '/')
$expectedLog = (Join-Path $dataPath 'careloop-test.err').Replace('\', '/')
$expectedBase = 'C:/Program Files/MySQL/MySQL Server 8.0'
if ($settings['port'] -ne '3307' -or $settings['bind-address'] -ne '127.0.0.1' -or
    $settings['datadir'] -ne $expectedData -or $settings['basedir'] -ne $expectedBase -or
    $settings['mysqlx'] -ne '0' -or $settings['pid-file'] -ne $expectedPid -or
    $settings['log-error'] -ne $expectedLog -or $settings.ContainsKey('skip-grant-tables')) {
    throw 'The dedicated MySQL config failed the isolated port, bind, datadir, X Protocol, or auth checks.'
}

$servicePid = Get-CareLoopServiceProcessId -ServiceName 'MySQL80'

$listeners = @(Get-CareLoopTcpListener -Port 3307)
if ($listeners.Count -gt 0) {
    if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1' -or
        -not (Test-Path -LiteralPath $pidPath)) {
        throw 'Port 3307 has an unexpected listener. No MySQL process was changed.'
    }
    $activePidText = (Get-Content -LiteralPath $pidPath -Raw).Trim()
    if ($activePidText -notmatch '^\d+$' -or [int]$activePidText -ne $listeners[0].OwningProcess -or
        [int]$activePidText -eq $servicePid) {
        throw 'The 3307 listener does not match the dedicated test PID file. No process was changed.'
    }
    $activeProcess = Get-Process -Id ([int]$activePidText) -ErrorAction Stop
    if ($activeProcess.ProcessName -ne 'mysqld' -or $activeProcess.Path -ne $mysqldPath) {
        throw 'The 3307 listener is not the expected dedicated MySQL executable.'
    }
    Write-Output 'The isolated MySQL test server is already verified on 127.0.0.1:3307.'
    return
}

if (Test-Path -LiteralPath $pidPath) {
    $pidText = (Get-Content -LiteralPath $pidPath -Raw).Trim()
    if ($pidText -notmatch '^\d+$') {
        throw 'The dedicated PID file is malformed. Do not delete it or start another server.'
    }
    $pidProcess = Get-Process -Id ([int]$pidText) -ErrorAction SilentlyContinue
    if ($pidProcess) {
        throw 'The dedicated PID file still points to a live process, but 3307 is not listening. Stop and inspect; no second server was started.'
    }
    throw 'The dedicated PID file is stale. It was left untouched; inspect it before starting MySQL.'
}

$otherServers = @(Get-Process -Name mysqld -ErrorAction SilentlyContinue | Where-Object { $_.Id -ne $servicePid })
if ($otherServers.Count -gt 0) {
    throw 'Another mysqld process exists outside the MySQL80 service. Its datadir cannot be proven safe; no server was started.'
}

$started = Start-Process -FilePath $mysqldPath `
    -ArgumentList ('--defaults-file="' + $configPath + '"') `
    -WorkingDirectory $dataPath `
    -WindowStyle Hidden `
    -PassThru

$verified = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    Start-Sleep -Seconds 1
    $listeners = @(Get-CareLoopTcpListener -Port 3307)
    if ($listeners.Count -eq 1 -and $listeners[0].LocalAddress -eq '127.0.0.1' -and
        (Test-Path -LiteralPath $pidPath)) {
        $pidText = (Get-Content -LiteralPath $pidPath -Raw).Trim()
        $process = Get-Process -Id $listeners[0].OwningProcess -ErrorAction Stop
        if ($pidText -eq [string]$started.Id -and $listeners[0].OwningProcess -eq $started.Id -and
            $process.ProcessName -eq 'mysqld' -and $process.Path -eq $mysqldPath -and
            $started.Id -ne $servicePid) {
            $verified = $true
            break
        }
    }
    if (-not (Get-Process -Id $started.Id -ErrorAction SilentlyContinue)) {
        break
    }
}

if (-not $verified) {
    throw 'The dedicated server did not become the verified 127.0.0.1:3307 listener. No other process was stopped or altered; inspect the test error log.'
}

Write-Output 'Started the dedicated MySQL test process and verified 127.0.0.1:3307.'
