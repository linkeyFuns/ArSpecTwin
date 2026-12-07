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
        throw 'Prepared project Python missing; see docs/research_demo.zh.md. No installation performed.'
    }
    if (-not (Test-Path -LiteralPath (Join-Path $CompatibilityDirectory 'compatibility.manifest.json') -PathType Leaf)) {
        throw 'Verified compatibility inventory missing. See docs/m2_archive_compatibility.zh.md.'
    }
    if (-not $SessionDirectory) {
        $SessionDirectory = 'reports/research_demo_session_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
    }
    if (Test-Path -LiteralPath $SessionDirectory) { throw 'New session directory required; existing session preserved.' }
    $taskArguments = @('-B', '-X', 'utf8', '-m', 'workflows.serve_m2_pixel_residuals', $CompatibilityDirectory, $SessionDirectory)
    if ($CheckOnly) {
        [ordered]@{status='planned_only'; working_directory=$RepoRoot; python=$taskPython; arguments=$taskArguments; scientific_execution_requested=$false} | ConvertTo-Json -Depth 4
        return
    }
    Write-Host 'Starting saved research demo. Source verification can take several minutes.'
    Write-Host 'Wait for the platform URL. Tour: /nodes/2.5/zero_onset/index.zh.html'
    Write-Host 'Spectra -> brightness rankings -> signed residuals -> /mechanisms/index.zh.html'
    Write-Host 'Chinese/English instructions: docs/research_demo.zh.md and docs/research_demo.en.md'
    Write-Host 'Stop this owned session with Ctrl+C after active work finishes.'
    & $taskPython @taskArguments
    if ($LASTEXITCODE -ne 0) { throw "Demo exited with $LASTEXITCODE; session retained: $SessionDirectory" }
}
finally { Pop-Location }
