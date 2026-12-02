# Additive step-145 entry: the old research launcher remains unchanged.
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [ValidateSet('zh', 'en')][string]$Language = 'zh',
    [ValidateRange(0, 65535)][int]$Port = 0
)
$ErrorActionPreference = 'Stop'
$factorialPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $factorialPython -PathType Leaf)) {
    throw 'Local environment is missing. No automatic installation is performed.'
}
$factorialArguments = @('-X', 'utf8', '-m', 'workflows.serve_factorial_overview', '--language', $Language, '--port', "$Port")
if ($CheckOnly) { $factorialArguments += '--check-only' }
Push-Location -LiteralPath $PSScriptRoot
try {
    & $factorialPython @factorialArguments
    if ($LASTEXITCODE -ne 0) { throw "Complete research overview exited with code $LASTEXITCODE." }
}
finally { Pop-Location }
