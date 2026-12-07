# Existing local environment only. Default is read-only; no automatic installation or browser.
[CmdletBinding()]
param(
    [ValidateSet('check', 'execute', 'status')][string]$Action = 'check',
    [string]$Config = 'configs/simulate/ar_i_m1_code_ready_v0.1.0.yaml',
    [string]$OutputDirectory,
    [ValidateSet('scenario', 'dual_width')][string]$Kind = 'scenario',
    [ValidateSet('zh', 'en')][string]$Language = 'zh'
)
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ErrorActionPreference = 'Stop'
$readyPython = Join-Path $RepoRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $readyPython -PathType Leaf)) {
    throw 'Local .venv is missing; nothing was installed. See docs/code_ready_guide.zh.md or .en.md.'
}
$readyArguments = @('-B', '-X', 'utf8', '-m', 'workflows.run_code_ready', $Action.ToLowerInvariant(), '--config', $Config, '--kind', $Kind.ToLowerInvariant(), '--language', $Language.ToLowerInvariant())
if ($OutputDirectory) { $readyArguments += @('--directory', $OutputDirectory) }
Push-Location -LiteralPath $RepoRoot
try {
    & $readyPython @readyArguments
    if ($LASTEXITCODE -ne 0) { throw "Code-preparation entry exited with code $LASTEXITCODE; see JSON above. No retry requested." }
}
finally { Pop-Location }
