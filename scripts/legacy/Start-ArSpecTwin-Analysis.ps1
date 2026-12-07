# Independent read-only analysis launcher; no downloads, policy changes or scientific work.
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$OpenBrowser,
    [switch]$Json,
    [ValidateSet('zh', 'en')][string]$Language = 'zh',
    [ValidateRange(1024, 65535)][int]$Port,
    [string]$SessionDirectory
)
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

$ErrorActionPreference = 'Stop'
$arspecAnalysisPython = Join-Path $RepoRoot '.venv\Scripts\python.exe'
$arspecAnalysisConfig = Join-Path $RepoRoot 'configs\datasets\ar_i_m1_analysis_launcher_v0.1.0.yaml'
if (-not (Test-Path -LiteralPath $arspecAnalysisPython -PathType Leaf)) {
    throw 'Project .venv is missing. Nothing was installed; see docs/m1_analysis_launcher.zh.md or .en.md.'
}
if ($CheckOnly -and ($OpenBrowser -or $SessionDirectory)) {
    throw 'CheckOnly never starts a process, opens a browser or writes a session.'
}
$arspecAnalysisCommand = if ($CheckOnly) { 'check' } else { 'start' }
$arspecAnalysisArguments = @('-X', 'utf8', '-m', 'workflows.launch_analysis', $arspecAnalysisCommand, $arspecAnalysisConfig, '--language', $Language)
if ($PSBoundParameters.ContainsKey('Port')) { $arspecAnalysisArguments += @('--port', [string]$Port) }
if ($OpenBrowser) { $arspecAnalysisArguments += '--open-browser' }
if ($Json) { $arspecAnalysisArguments += '--json' }
if ($SessionDirectory) { $arspecAnalysisArguments += @('--session-directory', $SessionDirectory) }
Push-Location -LiteralPath $RepoRoot
try {
    & $arspecAnalysisPython @arspecAnalysisArguments
    $arspecAnalysisExitCode = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $arspecAnalysisExitCode
