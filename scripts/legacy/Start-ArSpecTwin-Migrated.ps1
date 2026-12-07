# Fully local workspace; imported historical outcomes are not scientific re-execution.
[CmdletBinding()]
param(
    [ValidateSet('demo', 'scenarios')][string]$Mode = 'scenarios',
    [switch]$CheckOnly,
    [ValidateSet('zh', 'en')][string]$Language = 'zh',
    [ValidateRange(0, 65535)][int]$Port = 0,
    [string]$SessionDirectory
)
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ErrorActionPreference = 'Stop'
$migrationPython = Join-Path $RepoRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $migrationPython -PathType Leaf)) {
    throw 'Copied environment is missing; no automatic installations are performed.'
}
$migrationArguments = @('-X', 'utf8', '-m', 'workflows.serve_migrated_workspace', $Mode, '--port', "$Port", '--language', $Language)
if ($CheckOnly) { $migrationArguments += '--check-only' }
elseif ($Mode -eq 'scenarios') {
    if (-not $SessionDirectory) {
        $migrationSessionName = 'm1_scenario_session_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [guid]::NewGuid().ToString('N').Substring(0,8)
        $SessionDirectory = Join-Path $RepoRoot "reports/$migrationSessionName"
    }
    $migrationArguments += @('--session-directory', $SessionDirectory)
}
Push-Location -LiteralPath $RepoRoot
try {
    & $migrationPython @migrationArguments
    if ($LASTEXITCODE -ne 0) { throw "Migrated entry exited with code $LASTEXITCODE." }
}
finally { Pop-Location }
