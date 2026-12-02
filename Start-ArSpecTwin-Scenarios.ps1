# Existing environment only. No installs, security changes or automatic scientific runs.
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [ValidateSet('zh', 'en')][string]$Language = 'zh',
    [ValidateRange(0, 65535)][int]$Port = 0,
    [string]$SessionDirectory
)
$ErrorActionPreference = 'Stop'
$scenarioPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
$scenarioConfig = Join-Path $PSScriptRoot 'configs/platform/ar_i_m1_scenario_browser_v0.1.0.yaml'
if (-not (Test-Path -LiteralPath $scenarioPython -PathType Leaf)) {
    throw 'Project .venv is missing; no environment changes are made automatically.'
}
$scenarioArguments = @('-X', 'utf8', '-m', 'workflows.serve_scenario_browser', $scenarioConfig, '--port', "$Port", '--language', $Language)
if ($CheckOnly) { $scenarioArguments += '--check-only' }
else {
    if (-not $SessionDirectory) {
        $scenarioSessionName = 'm1_scenario_session_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [guid]::NewGuid().ToString('N').Substring(0, 8)
        $SessionDirectory = Join-Path $PSScriptRoot "reports/$scenarioSessionName"
    }
    $scenarioArguments += @('--session-directory', $SessionDirectory)
}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $scenarioPython @scenarioArguments
    if ($LASTEXITCODE -ne 0) { throw "Scenario entry exited with code $LASTEXITCODE." }
}
finally { Pop-Location }
