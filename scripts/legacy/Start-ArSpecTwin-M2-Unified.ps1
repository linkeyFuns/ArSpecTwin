[CmdletBinding()]
param([string]$CompatibilityDirectory = 'reports/m2_archive_compatibility_20261024_v0.1.0')
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $RepoRoot
try {
    $taskPython = Join-Path $RepoRoot '.venv-engineering-20261023/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $taskPython -PathType Leaf)) {
        throw 'Prepared project Python environment missing; no automatic installation.'
    }
    $taskManifest = Join-Path $CompatibilityDirectory 'compatibility.manifest.json'
    if (-not (Test-Path -LiteralPath $taskManifest -PathType Leaf)) {
        throw 'Explicit verified compatibility inventory required. See docs/m2_archive_compatibility.zh.md.'
    }
    $taskSession = 'reports/m2_unified_platform_session_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
    Write-Host 'Starting unified M2 platform with explicit historical-source compatibility.'
    & $taskPython -B -X utf8 -m workflows.m2_archive_compatibility serve $CompatibilityDirectory $taskSession
    if ($LASTEXITCODE -ne 0) { throw "Platform exited with $LASTEXITCODE; session retained: $taskSession" }
}
finally { Pop-Location }
