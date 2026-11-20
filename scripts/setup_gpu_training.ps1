$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$uvPath = Join-Path $projectRoot '.tools\uv-bootstrap\bin\uv.exe'
$basePython = Join-Path $projectRoot '.venv\Scripts\python.exe'
$gpuPython = Join-Path $projectRoot '.local\gpu-venv\Scripts\python.exe'
$cachePath = Join-Path $projectRoot '.local\uv-cache'
Push-Location $projectRoot
try {
    if (-not (Test-Path -LiteralPath $gpuPython)) {
        & $uvPath venv --cache-dir $cachePath --python $basePython '.local/gpu-venv'
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the separate GPU environment' }
    }
    & $uvPath pip install --cache-dir $cachePath --python $gpuPython 'torch==2.8.0' --index-url 'https://download.pytorch.org/whl/cu126'
    if ($LASTEXITCODE -ne 0) { throw 'CUDA PyTorch installation failed' }
    & $uvPath pip install --cache-dir $cachePath --python $gpuPython -r 'research/requirements.txt' 'numpy==2.2.6' 'soundfile==0.13.1' 'pyyaml==6.0.3' 'httpx==0.28.1'
    if ($LASTEXITCODE -ne 0) { throw 'Training dependency installation failed' }
    & $gpuPython 'scripts/profile_research_gpu.py'
    if ($LASTEXITCODE -ne 0) { throw 'GPU profile failed; no real training was started' }
} finally {
    Pop-Location
}
Write-Output 'Separate CUDA training environment verified. The studio environment was preserved.'
