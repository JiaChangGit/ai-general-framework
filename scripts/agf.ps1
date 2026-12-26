# Starts agf with a Python that is new enough: the one install.ps1 prepared, or one of this computer. `--find-python` only looks.
# Each one is tried before it is used: on a new Windows `python` is a shortcut to the Microsoft Store that runs nothing (2026-12-26).
$ErrorActionPreference = 'Continue'
$found = $null
$prepared = Get-ChildItem -Path (Join-Path $PSScriptRoot '..\.tools\python\cpython-3*\python.exe') -ErrorAction SilentlyContinue | Select-Object -First 1
$choices = @()
if ($prepared) { $choices += , @($prepared.FullName) }
$choices += , @('python')
$choices += , @('py', '-3')
$choices += , @('python3')
foreach ($choice in $choices) {
    if (-not (Get-Command $choice[0] -ErrorAction SilentlyContinue)) { continue }
    $before = @($choice | Select-Object -Skip 1)
    try { & $choice[0] @before -c 'import sys; sys.exit(sys.version_info < (3, 11))' *> $null } catch { continue }
    if ($LASTEXITCODE -eq 0) { $found = $choice; break }
}
if ($args.Count -eq 1 -and $args[0] -eq '--find-python') { if ($found) { exit 0 } else { exit 3 } }
if (-not $found) {
    [Console]::Error.WriteLine('agf: Python 3.11 or later is needed and was not found; run install.ps1 in the framework folder, which prepares one.')
    exit 3
}
$before = @($found | Select-Object -Skip 1)
& $found[0] @before -B (Join-Path $PSScriptRoot 'agf.py') @args
exit $LASTEXITCODE
