[CmdletBinding()]
param(
    [int]$Port = 8000,
    [switch]$NoBrowser,
    [switch]$Setup,
    [switch]$Rebuild
)

$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Project .venv is missing. Install the project environment first.'
}

$arguments = @('-X', 'utf8', '-m', 'arspectwin.web', '--port', "$Port")
if ($NoBrowser) { $arguments += '--no-browser' }
if ($Setup) { $arguments += '--setup' }
if ($Rebuild) { $arguments += '--build' }
& $python @arguments
exit $LASTEXITCODE
