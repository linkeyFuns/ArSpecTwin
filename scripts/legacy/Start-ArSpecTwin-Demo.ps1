# Existing environment only; no installs, policy changes, task runs or fits.
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [ValidateSet('zh', 'en')][string]$Language = 'zh',
    [ValidateRange(0, 65535)][int]$Port = 0
)
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ErrorActionPreference = 'Stop'
$demoPython = Join-Path $RepoRoot '.venv/Scripts/python.exe'
$demoConfig = Join-Path $RepoRoot 'configs/platform/ar_i_m1_demo_hub_v0.1.0.yaml'
if (-not (Test-Path -LiteralPath $demoPython -PathType Leaf)) {
    throw 'Project .venv is missing; no environment changes are made automatically.'
}
$demoArguments = @('-X', 'utf8', '-m', 'workflows.serve_demo_hub', $demoConfig, '--port', "$Port", '--language', $Language)
if ($CheckOnly) { $demoArguments += '--check-only' }
Push-Location -LiteralPath $RepoRoot
try {
    & $demoPython @demoArguments
    if ($LASTEXITCODE -ne 0) { throw "Demo exited with code $LASTEXITCODE. No scientific tasks were requested." }
}
finally { Pop-Location }
