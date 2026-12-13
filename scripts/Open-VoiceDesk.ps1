$ErrorActionPreference = 'Stop'
$rootDir = $PSScriptRoot
& (Join-Path $rootDir '.tui-venv\Scripts\python.exe') (Join-Path $rootDir 'desk_launch.py') '--restart'
if ($LASTEXITCODE -ne 0) { throw 'Voice Desk launcher failed' }
