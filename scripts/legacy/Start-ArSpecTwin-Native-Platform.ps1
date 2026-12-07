[CmdletBinding()]
param()
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $RepoRoot
try {
    $taskPython = Join-Path $RepoRoot '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $taskPython -PathType Leaf)) {
        throw 'Project Python environment is missing. No dependencies will be installed automatically.'
    }
    $taskSession = 'reports/m1_native_platform_session_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
    Write-Host 'Starting ArSpecTwin native-job platform. No automatic simulations or predictions.'
    & $taskPython -X utf8 -m workflows.serve_native_platform configs/platform/ar_i_m1_native_platform_v0.1.0.yaml $taskSession
    $taskExitCode = $LASTEXITCODE
    if ($taskExitCode -ne 0) { throw "Platform exited with code $taskExitCode. Session artifacts are retained: $taskSession" }
}
finally {
    Pop-Location
}
