param(
    [Parameter(Mandatory=$true)][string]$SessionFile,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
$resolvedOutput = [System.IO.Path]::GetFullPath($OutputDirectory)
$localRoot = [System.IO.Path]::GetFullPath((Join-Path $projectRoot '.local')) + [System.IO.Path]::DirectorySeparatorChar
if (-not $resolvedOutput.StartsWith($localRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw 'Choose a new output folder beneath the ignored project .local directory.'
}
if (Test-Path -LiteralPath $resolvedOutput) { throw 'Output folder already exists. Choose a new folder; no data was overwritten.' }
$listeners = @(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)
$apiOwners = @($listeners | Select-Object -ExpandProperty OwningProcess -Unique)
foreach ($apiOwner in $apiOwners) {
    $apiProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$apiOwner"
    if ($apiProcess.CommandLine -notmatch 'apps\.api\.main:app' -or
        $apiProcess.CommandLine -notmatch [regex]::Escape($projectRoot)) {
        throw 'Port 8000 belongs to another application. No process was stopped.'
    }
}
Push-Location $projectRoot
try {
    foreach ($apiOwner in $apiOwners) { Stop-Process -Id $apiOwner }
    try {
        & $pythonPath -m scripts.build_mac_transfer --output $resolvedOutput --snapshot --session $SessionFile
        if ($LASTEXITCODE -ne 0) { throw 'Private snapshot failed; the source project is retained.' }
    } finally {
        if ($apiOwners.Count -gt 0) { & (Join-Path $PSScriptRoot 'restart_api.ps1') }
    }
    $bundlePath = Join-Path $resolvedOutput 'staging\project.bundle'
    & git bundle create $bundlePath --all
    if ($LASTEXITCODE -ne 0) { throw 'Offline Git bundle creation failed' }
    & git bundle verify $bundlePath
    if ($LASTEXITCODE -ne 0) { throw 'Offline Git bundle verification failed' }
    & $pythonPath -m scripts.build_mac_transfer --output $resolvedOutput
    if ($LASTEXITCODE -ne 0) { throw 'Archive build failed. Keep the source; inspect the error before retrying.' }
} finally { Pop-Location }
