[CmdletBinding()]
param(
    [string]$CompatibilityDirectory = 'reports/m2_archive_compatibility_20261024_v0.1.0',
    [string]$SessionDirectory,
    [switch]$CheckOnly
)
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $RepoRoot
try {
    $taskPython = Join-Path $RepoRoot '.venv-engineering-20261023/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $taskPython -PathType Leaf)) {
        throw 'Prepared project Python missing; see docs/configured_startup.zh.md. No installation performed.'
    }
    if (-not (Test-Path -LiteralPath (Join-Path $CompatibilityDirectory 'compatibility.manifest.json') -PathType Leaf)) {
        throw 'Verified compatibility inventory missing. See docs/m2_archive_compatibility.zh.md.'
    }
    if (-not $SessionDirectory) {
        $SessionDirectory = 'reports/configured_session_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
    }
    if (Test-Path -LiteralPath $SessionDirectory) { throw 'New session directory required; existing session preserved.' }
    $taskArguments = @('-B', '-X', 'utf8', '-m', 'workflows.serve_m2_configured_integrated', $CompatibilityDirectory, $SessionDirectory)
    if ($CheckOnly) {
        [ordered]@{status='planned_only'; working_directory=$RepoRoot; python=$taskPython; arguments=$taskArguments; scientific_execution_requested=$false; configured_page='/configured/index.zh.html'} | ConvertTo-Json -Depth 4
        return
    }
    Write-Host 'Starting configured research platform. Source verification can take several minutes.'
    Write-Host 'After the hub URL is printed, open /configured/index.zh.html (English: /configured/index.en.html).'
    Write-Host 'Opening a page does not submit calculations. Submit one condition explicitly.'
    Write-Host 'Instructions: docs/configured_startup.zh.md and docs/configured_startup.en.md'
    Write-Host 'Stop through the hub session control after active work finishes, or Ctrl+C.'
    & $taskPython @taskArguments
    if ($LASTEXITCODE -ne 0) { throw "Configured platform exited with $LASTEXITCODE; session retained: $SessionDirectory" }
}
finally { Pop-Location }
