[CmdletBinding()]
param()
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $RepoRoot
try {
    $taskPython = Join-Path $RepoRoot '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $taskPython -PathType Leaf)) {
        throw 'Project Python environment is missing; nothing will be installed automatically.'
    }
    $taskSession = 'reports/m1_native_status_session_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
    Write-Host 'Starting native platform v0.1.1. No automatic simulations, predictions or recovery.'
    & $taskPython -X utf8 -m workflows.serve_native_status_platform configs/platform/ar_i_m1_native_platform_v0.1.0.yaml $taskSession
    if ($LASTEXITCODE -ne 0) { throw "Platform exit code $LASTEXITCODE. Session retained: $taskSession" }
}
finally { Pop-Location }
