param(
    [int]$Steps = 5000,
    [ValidatePattern('^[A-Za-z0-9_-]{1,80}$')][string]$RunName = 'gpu-v4',
    [ValidatePattern('^[A-Za-z0-9_-]{1,80}$')][string]$ArtifactName = 'bharat-flow-v4',
    [switch]$ConnectStudio
)
$ErrorActionPreference = 'Stop'
if ($Steps -lt 1) { throw 'Training steps must be positive' }
$projectRoot = Split-Path -Parent $PSScriptRoot
$gpuPython = Join-Path $projectRoot '.local\gpu-venv\Scripts\python.exe'
$basePython = Join-Path $projectRoot '.venv\Scripts\python.exe'
$runFolder = Join-Path $projectRoot "data\training-v4\runs\$RunName"
$artifactFolder = Join-Path $projectRoot "data\models\$ArtifactName"
Push-Location $projectRoot
try {
    if (-not (Test-Path -LiteralPath $gpuPython)) { & '.\scripts\setup_gpu_training.ps1' }
    if (-not (Test-Path -LiteralPath 'data\training-v4\manifests\train.jsonl')) {
        & $basePython 'scripts/prepare_research_data.py' --output data/training-v4 --sample-rate 24000 --speakers-per-archive 20 --clips-per-speaker 16 --budget-mb-per-dataset 1024 --max-seconds 6 --workers 4
        if ($LASTEXITCODE -ne 0) { throw 'Public corpus preparation failed' }
    }
    $statusPath = Join-Path $runFolder 'run.json'
    $checkpoint = Join-Path $runFolder 'checkpoint.pt'
    $completed = 0
    $existingManifest = Join-Path $artifactFolder 'manifest.json'
    if (Test-Path -LiteralPath $existingManifest) {
        $built = Get-Content -LiteralPath $existingManifest -Raw | ConvertFrom-Json
        if ($built.training_steps_completed -lt $Steps) { throw 'Use a new ArtifactName when extending training; existing model artifacts are immutable.' }
        if (-not (Test-Path -LiteralPath $statusPath) -or ($built.training_run_name -and $built.training_run_name -ne $RunName)) {
            throw 'Use a new ArtifactName for a different training run.'
        }
    }
    if (Test-Path -LiteralPath $statusPath) {
        $runStatus = Get-Content -LiteralPath $statusPath -Raw | ConvertFrom-Json
        if ($runStatus.status -eq 'running') { throw 'This run is already marked running. Wait for it or use the documented explicit checkpoint-recovery command.' }
        $completed = $runStatus.steps_completed
        if ((Test-Path -LiteralPath $existingManifest) -and $built.training_data_manifest_sha256 -ne $runStatus.manifest_sha256) {
            throw 'Existing artifact belongs to a different corpus/run. Use a new ArtifactName.'
        }
    }
    if ($completed -lt $Steps) {
        $trainArguments = @('scripts/train_research_model.py','--config','research/configs/laptop_gpu_v4.yaml','--manifests','data/training-v4/manifests','--output',$runFolder,'--steps',"$Steps")
        if (Test-Path -LiteralPath $checkpoint) { $trainArguments += @('--resume',$checkpoint) }
        & $gpuPython @trainArguments
        if ($LASTEXITCODE -ne 0) { throw 'Training failed; a retained checkpoint may be resumed explicitly' }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $artifactFolder 'manifest.json'))) {
        & $gpuPython 'scripts/export_research_model.py' --checkpoint (Join-Path $runFolder 'best-checkpoint.pt') --run $statusPath --output $artifactFolder
        if ($LASTEXITCODE -ne 0) { throw 'Model export failed' }
    }
    & $gpuPython 'scripts/build_model_samples.py' --model (Join-Path $artifactFolder 'model.pt') --corpus data/training-v4 --device cuda
    if ($LASTEXITCODE -ne 0) { throw 'Research sample generation failed' }
    & $basePython 'scripts/evaluate_research_asr.py' --cases data/training-v4/evaluation/asr-cases.json --output data/training-v4/evaluation/asr-report.json
    if ($LASTEXITCODE -ne 0) { throw 'Independent ASR check failed; no quality acceptance is implied' }
    & $basePython 'scripts/record_model_quality.py' --artifact $artifactFolder --report data/training-v4/evaluation/asr-report.json --run-name $RunName
    if ($LASTEXITCODE -ne 0) { throw 'Model quality metadata could not be recorded' }
    if ($ConnectStudio) {
        & $basePython 'scripts/configure_model_lab.py' --corpus data/training-v4 --artifact $artifactFolder
        if ($LASTEXITCODE -ne 0) { throw 'Model lab configuration failed' }
        & '.\scripts\restart_api.ps1'
    }
} finally { Pop-Location }
Write-Output "Research model artifact: $artifactFolder"
Write-Output 'This is a built research candidate. Human voice quality and speaker identity still require evaluation.'
