[CmdletBinding()]
param([switch]$WithArchive)
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $RepoRoot
try {
    $taskPython = Join-Path $RepoRoot '.venv-engineering-20261023/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $taskPython -PathType Leaf)) {
        throw 'Prepared project Python environment missing; no automatic installation.'
    }
    $taskSession = 'reports/m2_platform_session_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
    Write-Host 'Starting explicit M2 simulation. Opening pages does not compute.'
    $taskArguments = @('-B', '-X', 'utf8', '-m', 'workflows.serve_m2_platform', 'configs/platform/ar_i_m1_archive_platform_v0.1.0.yaml', $taskSession)
    if ($WithArchive) { $taskArguments += '--with-archive' }
    & $taskPython @taskArguments
    if ($LASTEXITCODE -ne 0) { throw "Platform exited with $LASTEXITCODE; session retained: $taskSession" }
}
finally { Pop-Location }
