# Example: .\scripts\test-native-windows.ps1 -TempParent D:\Doc
# Use a short writable parent. Give pytest a new directory on every run.
param(
    [Parameter(Mandatory)][string]$TempParent,
    [string[]]$Cases = @('tests/api', 'tests/orchestration/test_versions.py', 'tests/orchestration/test_feedback.py')
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repo 'backend\.venv\Scripts\python.exe'
$base = Join-Path (Resolve-Path -LiteralPath $TempParent).Path ('oc-' + [guid]::NewGuid().ToString('N').Substring(0, 10))
$oldPath = $env:PYTHONPATH
$oldUtf8 = $env:PYTHONUTF8
Push-Location $repo
try {
    $env:PYTHONPATH = Join-Path $repo 'backend\src'
    $env:PYTHONUTF8 = '1'
    node --test tests/native_auth_logic.cjs tests/native_library_logic.cjs tests/native_library_cancel.cjs
    if ($LASTEXITCODE -ne 0) { throw 'Native tests failed' }
    Set-Location backend
    Write-Host "pytest temporary directory $base"
    & $python -m pytest --basetemp=$base --tb=short @Cases
    if ($LASTEXITCODE -ne 0) { throw 'Backend tests failed' }
} finally {
    $env:PYTHONPATH = $oldPath
    $env:PYTHONUTF8 = $oldUtf8
    Pop-Location
}
