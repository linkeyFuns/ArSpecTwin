param([int]$Port = 8768)
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ErrorActionPreference = 'Stop'
$projectPath = $RepoRoot
$pythonPath = Join-Path $projectPath '.venv/Scripts/python.exe'
$configPath = Join-Path $projectPath 'configs/learn/ar_i_m1_prediction_browser_v0.1.0.yaml'
$sessionName = 'm1_prediction_browser_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff')
$outputPath = Join-Path (Join-Path $projectPath 'reports') $sessionName
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Project Python environment not found.' }
Push-Location -LiteralPath $projectPath
try {
    Write-Host "Open http://127.0.0.1:$Port/ after the service reports ready. Ctrl+C stops it."
    & $pythonPath -X utf8 -m workflows.serve_frozen_predictions serve $configPath $outputPath --port $Port
    if ($LASTEXITCODE -ne 0) { throw 'Prediction browser did not exit successfully.' }
} finally { Pop-Location }
