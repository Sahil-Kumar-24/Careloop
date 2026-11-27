[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$credentialPath = Join-Path $projectRoot '.careloop-local\demo-logins.clixml'
if (-not (Test-Path -LiteralPath $credentialPath)) {
    throw 'Protected demo login credentials have not been created yet.'
}
$credentials = Import-Clixml -LiteralPath $credentialPath
if ($credentials -isnot [System.Collections.IDictionary]) {
    throw 'The protected demo login file is invalid.'
}

foreach ($email in @(
    'demo.caregiver@careloop.invalid',
    'demo.patient@careloop.invalid',
    'demo.doctor@careloop.invalid',
    'demo.nurse@careloop.invalid'
)) {
    $credential = $credentials[$email]
    if ($credential -isnot [System.Management.Automation.PSCredential] -or $credential.UserName -cne $email) {
        throw 'A protected demo login entry is missing or invalid.'
    }
    [pscustomobject]@{
        Email = $email
        Password = $credential.GetNetworkCredential().Password
    }
}
