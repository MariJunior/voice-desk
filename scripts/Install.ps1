param([string]$InstallDir = "$env:LOCALAPPDATA\VoiceDesk", [switch]$ModernASR)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'RuntimeFiles.ps1')
if (Test-Path -LiteralPath $InstallDir) {
    if (Get-ChildItem -LiteralPath $InstallDir -Force | Select-Object -First 1) {
        throw 'Install.ps1 requires an empty directory. Use Update-Code.ps1 for an existing installation.'
    }
}
$uv = Get-Command uv -ErrorAction Stop
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { throw 'FFmpeg is required and was not found in PATH.' }
New-Item -ItemType Directory -Force -Path $InstallDir,(Join-Path $InstallDir 'incoming'),(Join-Path $InstallDir 'logs'),(Join-Path $InstallDir 'state') | Out-Null
foreach ($file in Get-VoiceDeskFiles) {
    [IO.File]::Copy($file.FullName, (Join-Path (Get-Item -LiteralPath $InstallDir).FullName $file.Name))
}
# Keep the original standalone CLI available on new installations.
Copy-Item -LiteralPath (Join-Path $repo 'src\voice_desk\transcribe.py') -Destination $InstallDir
foreach ($name in 'config', 'summary-config', 'media-config') {
    Copy-Item -LiteralPath (Join-Path $repo "examples\$name.example.json") -Destination (Join-Path $InstallDir "$name.json")
}
$env:UV_CACHE_DIR = Join-Path $InstallDir 'state\uv-cache'
& $uv.Source venv (Join-Path $InstallDir '.tui-venv') --python 3.11
if ($LASTEXITCODE) { throw 'uv failed. Check the installation output.' }
& $uv.Source pip install --python (Join-Path $InstallDir '.tui-venv\Scripts\python.exe') --link-mode copy 'textual>=8.2,<9' 'psutil>=7.2,<8' 'yt-dlp[default]'
if ($LASTEXITCODE) { throw 'uv failed. Check the installation output.' }
& $uv.Source venv (Join-Path $InstallDir '.venv') --python 3.11
if ($LASTEXITCODE) { throw 'uv failed. Check the installation output.' }
& $uv.Source pip install --python (Join-Path $InstallDir '.venv\Scripts\python.exe') --link-mode copy 'faster-whisper>=1.2,<2'
if ($LASTEXITCODE) { throw 'uv failed. Check the installation output.' }
& $uv.Source venv (Join-Path $InstallDir '.whisperx-venv') --python 3.11
if ($LASTEXITCODE) { throw 'uv failed. Check the installation output.' }
& $uv.Source pip install --python (Join-Path $InstallDir '.whisperx-venv\Scripts\python.exe') --link-mode copy 'whisperx==3.8.6'
if ($LASTEXITCODE) { throw 'uv failed. Check the installation output.' }

if ($ModernASR) {
    & (Join-Path $repo 'scripts\Install-ASR.ps1') -InstallDir $InstallDir
    Copy-Item -LiteralPath (Join-Path $repo 'examples\asr-config.example.json') -Destination (Join-Path $InstallDir 'asr-config.json')
}
Write-Host "Installed in $InstallDir"
Write-Host 'Run Open-VoiceDesk.cmd. Models download on first use.'
