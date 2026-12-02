# Additive entry: old platform launchers and frozen scientific sources stay unchanged.
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [ValidateSet('zh', 'en')][string]$Language = 'zh',
    [ValidateRange(0, 65535)][int]$Port = 0
)
$ErrorActionPreference = 'Stop'
$researchPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $researchPython -PathType Leaf)) {
    throw 'Local environment is missing. No automatic installation is performed.'
}
$researchArguments = @('-X', 'utf8', '-m', 'workflows.serve_research_overview', '--language', $Language, '--port', "$Port")
if ($CheckOnly) { $researchArguments += '--check-only' }
Push-Location -LiteralPath $PSScriptRoot
try {
    & $researchPython @researchArguments
    if ($LASTEXITCODE -ne 0) { throw "Research overview exited with code $LASTEXITCODE." }
}
finally { Pop-Location }
