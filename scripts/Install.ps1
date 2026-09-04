param([string]$InstallDir = "$env:LOCALAPPDATA\VoiceDesk")
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$source = Join-Path $repo 'src\voice_desk'
$uv = Get-Command uv -ErrorAction Stop
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { throw 'FFmpeg is required and was not found in PATH.' }
New-Item -ItemType Directory -Force -Path $InstallDir,(Join-Path $InstallDir 'incoming'),(Join-Path $InstallDir 'logs'),(Join-Path $InstallDir 'state') | Out-Null
Copy-Item -Path (Join-Path $source '*.py') -Destination $InstallDir -Force
Copy-Item -LiteralPath (Join-Path $repo 'examples\config.example.json') -Destination (Join-Path $InstallDir 'config.json') -Force
Copy-Item -LiteralPath (Join-Path $repo 'examples\summary-config.example.json') -Destination (Join-Path $InstallDir 'summary-config.json') -Force
$env:UV_CACHE_DIR = Join-Path $InstallDir 'state\uv-cache'
& $uv.Source venv (Join-Path $InstallDir '.tui-venv') --python 3.11
& $uv.Source pip install --python (Join-Path $InstallDir '.tui-venv\Scripts\python.exe') --link-mode copy 'textual>=8.2,<9' 'psutil>=7.2,<8'
& $uv.Source venv (Join-Path $InstallDir '.venv') --python 3.11
& $uv.Source pip install --python (Join-Path $InstallDir '.venv\Scripts\python.exe') --link-mode copy 'faster-whisper>=1.2,<2'
& $uv.Source venv (Join-Path $InstallDir '.whisperx-venv') --python 3.11
& $uv.Source pip install --python (Join-Path $InstallDir '.whisperx-venv\Scripts\python.exe') --link-mode copy 'whisperx==3.8.6'

$runner = @'
$env:VOICE_DESK_ROOT = '__ROOT__'
$env:PYTHONUTF8 = '1'
$Host.UI.RawUI.WindowTitle = 'Voice Desk'
& '__ROOT__\.tui-venv\Scripts\python.exe' '__ROOT__\voice_desk.py'
'@.Replace('__ROOT__',$InstallDir)
$starter = @'
$env:VOICE_DESK_ROOT = '__ROOT__'
$created = $false
$guard = [System.Threading.Mutex]::new($false, 'Local\VoiceDeskService', [ref]$created)
$guard.Dispose()
if ($created) { Start-Process '__ROOT__\.tui-venv\Scripts\python.exe' -ArgumentList '-u','__ROOT__\desk_service.py' -WorkingDirectory '__ROOT__' -WindowStyle Hidden }
'@.Replace('__ROOT__',$InstallDir)
$opener = @'
@echo off
set VOICE_DESK_ROOT=__ROOT__
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "__ROOT__\Start-VoiceDesk.ps1"
"__ROOT__\.tui-venv\Scripts\python.exe" "__ROOT__\desk_launch.py"
'@.Replace('__ROOT__',$InstallDir)
Set-Content (Join-Path $InstallDir 'Run-VoiceDesk.ps1') $runner -Encoding utf8
Set-Content (Join-Path $InstallDir 'Start-VoiceDesk.ps1') $starter -Encoding utf8
Set-Content (Join-Path $InstallDir 'Open-VoiceDesk.cmd') $opener -Encoding ascii
Write-Host "Installed in $InstallDir"
Write-Host 'Run Open-VoiceDesk.cmd. Models download on first use.'
