$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
$listeners = @(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)
$apiOwners = @($listeners | Select-Object -ExpandProperty OwningProcess -Unique)
foreach ($apiOwner in $apiOwners) {
    $apiProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$apiOwner"
    if ($apiProcess.CommandLine -notmatch 'apps\.api\.main:app' -or
        $apiProcess.CommandLine -notmatch [regex]::Escape($projectRoot)) {
        throw 'Port 8000 belongs to another application. No process was stopped.'
    }
}
foreach ($apiOwner in $apiOwners) { Stop-Process -Id $apiOwner }
$logPath = Join-Path $projectRoot '.local\logs'
New-Item -ItemType Directory -Force -Path $logPath | Out-Null
Start-Process -FilePath $pythonPath -ArgumentList '-m','uvicorn','apps.api.main:app','--host','127.0.0.1','--port','8000','--no-access-log','--ws-max-size','20971520' -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logPath 'api.out.log') -RedirectStandardError (Join-Path $logPath 'api.err.log')
Write-Output 'Local API restarted. Refresh the studio at http://127.0.0.1:5173.'
