[CmdletBinding()]
param()
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $RepoRoot
try {
    $taskPython = Join-Path $RepoRoot '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $taskPython -PathType Leaf)) {
        throw 'Project Python environment missing; no automatic dependency installation.'
    }
    $taskSession = 'reports/m1_recovery_platform_session_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
    Write-Host 'Starting recovery platform. Browsing never simulates, predicts or fits.'
    & $taskPython -X utf8 -m workflows.serve_recovery_platform configs/platform/ar_i_m1_recovery_platform_v0.1.0.yaml $taskSession
    if ($LASTEXITCODE -ne 0) { throw "Platform exited with $LASTEXITCODE; session retained: $taskSession" }
}
finally { Pop-Location }
