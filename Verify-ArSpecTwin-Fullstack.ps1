[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Project .venv is missing.'
}

Push-Location $PSScriptRoot
try {
    & $python -m arspectwin.verify
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
