param(
    [ValidateSet('fast','whisperx')][string]$Mode,
    [ValidateSet('gigaam-quality','gigaam-fast','whisper-turbo','whisper-medium','whisper-small')][string]$Profile,
    [int]$Job = 0
)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.tui-venv\Scripts\python.exe'
$script = Join-Path $PSScriptRoot 'asr_profiles.py'
$env:PYTHONUTF8 = '1'
$arguments = @($script)
if ($Job) { $arguments += @('--job', $Job, '--profile', $Profile) }
elseif ($Mode) { $arguments += @('--mode', $Mode, '--profile', $Profile) }
& $python @arguments
if ($LASTEXITCODE) { throw 'Profile selection failed' }
