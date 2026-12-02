# Uses only the existing project environment. No downloads, policy changes or task reruns.
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [string]$ReportPath
)

$ErrorActionPreference = 'Stop'
$arspecPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$arspecConfig = Join-Path $PSScriptRoot 'configs\simulate\ar_i_m1_preparation_v0.1.1.yaml'
if (-not (Test-Path -LiteralPath $arspecPython -PathType Leaf)) {
    throw 'Project .venv is missing. See docs/m1_preparation.zh.md or .en.md; nothing was installed.'
}
$arspecArguments = @('-X', 'utf8', '-m', 'arspectwin.cli', 'simulate', 'prepare-m1', $arspecConfig)
if ($CheckOnly) { $arspecArguments += '--check-only' }
if ($ReportPath) { $arspecArguments += @('--report-path', $ReportPath) }
& $arspecPython @arspecArguments
exit $LASTEXITCODE
