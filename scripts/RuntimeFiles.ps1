# Only these files belong to a release. Keep machine-specific launchers local.
function Get-VoiceDeskFiles {
    $source = Join-Path (Split-Path $PSScriptRoot -Parent) 'src\voice_desk'
    foreach ($name in @(
        'asr_profiles.py', 'asr_runner.py', 'desk_core.py', 'desk_engine.py',
        'desk_launch.py', 'desk_service.py', 'desk_worker.py', 'media_import.py',
        'summary.py', 'voice_desk.py'
    )) {
        Get-Item -LiteralPath (Join-Path $source $name) -ErrorAction Stop
    }
    foreach ($name in @(
        'Open-VoiceDesk.cmd', 'Open-VoiceDesk.ps1', 'Run-VoiceDesk.ps1',
        'Start-VoiceDesk.ps1', 'Start-All.ps1', 'Start-Ollama.ps1',
        'Set-ASRProfile.ps1', 'Set-SummaryProfile.ps1'
    )) {
        Get-Item -LiteralPath (Join-Path $PSScriptRoot $name) -ErrorAction Stop
    }
}
