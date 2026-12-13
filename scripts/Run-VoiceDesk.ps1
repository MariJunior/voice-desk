$env:PYTHONUTF8 = '1'
$Host.UI.RawUI.WindowTitle = 'Voice Desk'
$rootDir = $PSScriptRoot
& (Join-Path $rootDir '.tui-venv\Scripts\python.exe') (Join-Path $rootDir 'voice_desk.py')
if ($LASTEXITCODE -ne 0) { Read-Host 'Voice Desk failed. Press Enter to close' }
