param([string]$InstallDir = "$env:LOCALAPPDATA\VoiceDesk")
$ErrorActionPreference = 'Stop'
$env:UV_CACHE_DIR = Join-Path $InstallDir 'state\uv-cache'
$env:UV_LINK_MODE = 'copy'
$python = Join-Path $InstallDir '.asr-venv\Scripts\python.exe'
$commit = '323ca6982c2238f9a7dd728e769dce09e1bcb908'
if (-not (Test-Path -LiteralPath $python)) {
    & uv venv --python 3.11 (Join-Path $InstallDir '.asr-venv')
    if ($LASTEXITCODE) { throw 'uv venv failed' }
}
& uv pip install --python $python 'torch==2.8.0' 'torchaudio==2.8.0' --index-url https://download.pytorch.org/whl/cpu
if ($LASTEXITCODE) { throw 'CPU PyTorch install failed' }
& uv pip install --python $python "gigaam @ git+https://github.com/salute-developers/GigaAM.git@$commit" 'silero-vad==6.3' soundfile
if ($LASTEXITCODE) { throw 'ASR install failed' }
Write-Host 'ASR dependencies ready. GigaAM weights download on first use.'
