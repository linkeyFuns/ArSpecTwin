[CmdletBinding()]
param(
    [switch]$WithHoldouts,
    [ValidateRange(0, 65535)][int]$Port = 8780,
    [ValidateNotNullOrEmpty()][string]$SessionDirectory
)
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

$ErrorActionPreference = 'Stop'
$python = Join-Path $RepoRoot '.venv-engineering-20261023/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Prepared project Python environment missing. See docs/m2_instrument_window_20261119.en.md.'
}
if (-not $PSBoundParameters.ContainsKey('SessionDirectory')) {
    $sessionId = (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
    $SessionDirectory = "reports/m2_window_session_$sessionId"
}

$arguments = @(
    '-B', '-X', 'utf8', '-m', 'workflows.serve_m2_window_platform',
    'reports/m2_window_700_900_figure_manifest_20261123_v0.1.0', $SessionDirectory,
    '--extra-window', 'reports/m2_cli_window_750_850_figure_manifest_20261120_v0.1.0',
    '--port', "$Port"
)
if ($WithHoldouts) {
    $arguments += @(
        '--holdout-results',
        'reports/m2_window_local_holdouts_700_900_20261128_v0.1.0',
        'reports/m2_window_local_gap_700_900_20261128_v0.1.0'
    )
}

Push-Location -LiteralPath $RepoRoot
try {
    & $python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "M2 window platform exited with code $LASTEXITCODE. Session path: $SessionDirectory"
    }
}
finally { Pop-Location }
