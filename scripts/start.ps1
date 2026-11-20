param([switch]$WithOllama)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
$nodePath = (Get-Command node.exe).Source
$logPath = Join-Path $projectRoot '.local\logs'
New-Item -ItemType Directory -Force -Path $logPath | Out-Null
if (-not (Test-Path -LiteralPath (Join-Path $projectRoot '.env'))) {
    & $pythonPath (Join-Path $PSScriptRoot 'bootstrap.py')
}
Push-Location $projectRoot
try { & $pythonPath -m alembic upgrade head } finally { Pop-Location }
if ($LASTEXITCODE -ne 0) { throw 'Database migration failed' }
$processes = @()
Push-Location $projectRoot
try {
    $useLocalClone = & $pythonPath -c "from apps.api.settings import Settings; s=Settings(); print('yes' if s.tts_worker_backend == 'f5_openbible_telugu' and s.tts_worker_url == 'http://127.0.0.1:8001' else 'no')"
} finally { Pop-Location }
if ($LASTEXITCODE -ne 0) { throw 'Could not read local speech configuration' }
if ($useLocalClone -eq 'yes') { & (Join-Path $PSScriptRoot 'start_clone_worker.ps1') }
if ($WithOllama) {
    $env:OLLAMA_MODELS = Join-Path $projectRoot 'data\models\ollama'
    $env:OLLAMA_HOST = '127.0.0.1:11434'
    $processes += Start-Process -FilePath (Get-Command ollama.exe).Source -ArgumentList 'serve' -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logPath 'ollama.out.log') -RedirectStandardError (Join-Path $logPath 'ollama.err.log')
}
$processes += Start-Process -FilePath $pythonPath -ArgumentList '-m','uvicorn','apps.api.main:app','--host','127.0.0.1','--port','8000','--no-access-log','--ws-max-size','20971520' -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logPath 'api.out.log') -RedirectStandardError (Join-Path $logPath 'api.err.log')
$processes += Start-Process -FilePath $nodePath -ArgumentList 'node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5173','--strictPort' -WorkingDirectory (Join-Path $projectRoot 'apps\web') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logPath 'web.out.log') -RedirectStandardError (Join-Path $logPath 'web.err.log')
$processes | Select-Object Id,ProcessName | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $projectRoot '.local\processes.json')
Write-Output 'Studio: http://127.0.0.1:5173 — API: http://127.0.0.1:8000/docs'
Write-Output 'Process IDs saved to .local/processes.json. Close only these task processes when finished.'
