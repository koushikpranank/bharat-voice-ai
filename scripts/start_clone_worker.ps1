param([switch]$Restart)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.local\gpu-venv\Scripts\python.exe'
$listeners = @(Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue)
$portOwners = @($listeners | Select-Object -ExpandProperty OwningProcess -Unique)
foreach ($workerOwner in $portOwners) {
    $workerProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$workerOwner"
    if ($workerProcess.CommandLine -notmatch 'scripts\.serve_clone' -or
        $workerProcess.CommandLine -notmatch [regex]::Escape($projectRoot)) {
        throw 'Port 8001 belongs to another application. No process was stopped.'
    }
}
# Model loading precedes binding port 8001. Include our starting processes so a
# restart cannot launch a second GPU model during that interval.
$ownedProcesses = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
    $_.CommandLine -match 'scripts\.serve_clone' -and
    $_.CommandLine -match [regex]::Escape($projectRoot)
})
$workerOwners = @(@($portOwners) + @($ownedProcesses | Select-Object -ExpandProperty ProcessId) | Select-Object -Unique)
if ($workerOwners.Count -gt 0 -and -not $Restart) {
    Write-Output 'The project reference-voice worker is already running.'
    return
}
foreach ($workerOwner in $workerOwners) { Stop-Process -Id $workerOwner -ErrorAction SilentlyContinue }
$logPath = Join-Path $projectRoot '.local\logs'
New-Item -ItemType Directory -Force -Path $logPath | Out-Null
Start-Process -FilePath $pythonPath -ArgumentList '-m','scripts.serve_clone' -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logPath 'clone.out.log') -RedirectStandardError (Join-Path $logPath 'clone.err.log')
Write-Output 'Private reference worker starting on port 8001. Check its health before connecting the studio.'
