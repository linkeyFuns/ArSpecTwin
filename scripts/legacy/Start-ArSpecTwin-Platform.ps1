param()
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ErrorActionPreference = 'Stop'
$projectPath = $RepoRoot
$pythonPath = Join-Path $projectPath '.venv/Scripts/python.exe'
$configPath = Join-Path $projectPath 'configs/platform/ar_i_m1_platform_v0.1.0.yaml'
$sessionName = 'm1_platform_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff')
$outputPath = Join-Path (Join-Path $projectPath 'reports') $sessionName
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Project Python environment not found.' }
Push-Location -LiteralPath $projectPath
try {
    Write-Host 'Open http://127.0.0.1:8770/ after the service reports ready.'
    Write-Host 'The platform Stop button closes only this session. Idle Ctrl+C also stops it.'
    & $pythonPath -X utf8 -m workflows.serve_platform serve $configPath $outputPath
    if ($LASTEXITCODE -ne 0) { throw 'Platform did not exit successfully; see its saved session state.' }
} finally { Pop-Location }
