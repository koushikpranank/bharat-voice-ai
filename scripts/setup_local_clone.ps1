param([switch]$Download)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$uvPath = Join-Path $projectRoot '.tools\uv-bootstrap\bin\uv.exe'
$gpuPython = Join-Path $projectRoot '.local\gpu-venv\Scripts\python.exe'
$basePython = Join-Path $projectRoot '.venv\Scripts\python.exe'
$cachePath = Join-Path $projectRoot '.local\uv-cache'
Push-Location $projectRoot
try {
    if (-not (Test-Path -LiteralPath $gpuPython)) {
        & $uvPath venv --cache-dir $cachePath --python $basePython '.local/gpu-venv'
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the isolated CUDA environment' }
    }
    & $uvPath pip install --cache-dir $cachePath --python $gpuPython 'torch==2.8.0+cu126' 'torchaudio==2.8.0+cu126' --index-url 'https://download.pytorch.org/whl/cu126'
    if ($LASTEXITCODE -ne 0) { throw 'CUDA runtime installation failed' }
    & $uvPath pip install --cache-dir $cachePath --python $gpuPython --no-deps 'f5-tts==1.1.22'
    if ($LASTEXITCODE -ne 0) { throw 'Pinned F5 package installation failed' }
    & $uvPath pip install --cache-dir $cachePath --python $gpuPython -r 'services/f5_worker/requirements.txt'
    if ($LASTEXITCODE -ne 0) { throw 'Reference worker dependency installation failed' }
    $setupArguments = @('-m','scripts.setup_local_clone')
    if ($Download) { $setupArguments += '--download' }
    & $basePython @setupArguments
    if ($LASTEXITCODE -ne 0) { throw 'Reference checkpoint verification failed' }
    & $basePython -m scripts.configure_local_clone
    if ($LASTEXITCODE -ne 0) { throw 'Private worker configuration failed' }
} finally { Pop-Location }
Write-Output 'Reference worker assets prepared. Run scripts/start_clone_worker.ps1 next.'
