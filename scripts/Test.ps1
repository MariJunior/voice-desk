$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$python = Get-Command python -ErrorAction Stop
$tests = Get-ChildItem (Join-Path $repo 'tests') -Filter 'test_*.py' | Sort-Object Name
foreach ($test in $tests) {
    $env:PYTHONPATH = Join-Path $repo 'src\voice_desk'
    & $python.Source $test.FullName
    if ($LASTEXITCODE -ne 0) { throw "Test failed: $($test.Name)" }
}
