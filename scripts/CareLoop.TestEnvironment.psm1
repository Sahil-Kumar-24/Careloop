function Get-CareLoopTcpListener {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [ValidateRange(1, 65535)]
        [int]$Port
    )

    $netstat = Join-Path $env:SystemRoot 'System32\netstat.exe'
    if (-not (Test-Path -LiteralPath $netstat)) {
        throw 'Windows netstat is unavailable; listener ownership cannot be checked.'
    }
    $lines = @(& $netstat -ano -p tcp 2>$null)
    if ($LASTEXITCODE -ne 0) {
        throw 'Windows netstat failed; listener ownership cannot be checked.'
    }

    foreach ($line in $lines) {
        if ($line -match '^\s*TCP\s+(?<local>\S+)\s+\S+\s+LISTENING\s+(?<pid>\d+)\s*$') {
            $endpoint = $matches.local
            $ownerPid = [int]$matches.pid
            if ($endpoint -match '^(?<address>.*):(?<port>\d+)$' -and [int]$matches.port -eq $Port) {
                [pscustomobject]@{
                    LocalAddress = $matches.address.Trim('[', ']')
                    LocalPort = [int]$Port
                    OwningProcess = $ownerPid
                }
            }
        }
    }
}

function Get-CareLoopServiceProcessId {
    [CmdletBinding()]
    param([Parameter(Mandatory = $true)][string]$ServiceName)

    $output = @(& sc.exe queryex $ServiceName 2>$null)
    if ($LASTEXITCODE -ne 0 -or $output.Count -eq 0) {
        throw "Could not inspect the $ServiceName process identity."
    }
    foreach ($line in $output) {
        if ($line -match 'PID\s*:\s*(\d+)') {
            return [int]$matches[1]
        }
    }
    return 0
}

Export-ModuleMember -Function Get-CareLoopTcpListener, Get-CareLoopServiceProcessId
