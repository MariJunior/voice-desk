$ErrorActionPreference = 'Stop'
$rootDir = $PSScriptRoot
$logDir = Join-Path $rootDir 'logs'
$startupLog = Join-Path $logDir 'startup.log'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

function Write-StartupLog([string]$message) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $message"
    Add-Content -LiteralPath $startupLog -Value $line -Encoding utf8
}

function Invoke-StartupStep([string]$name, [string]$script) {
    try {
        Write-StartupLog "${name}: starting"
        & $script
        Write-StartupLog "${name}: ready"
    } catch {
        Write-StartupLog "${name}: ERROR - $($_.Exception.Message)"
    }
}

Write-StartupLog 'Voice Desk startup started'
$sync = Join-Path $rootDir 'Start-Syncthing.ps1'
if (Test-Path -LiteralPath $sync -PathType Leaf) {
    Invoke-StartupStep 'Syncthing' $sync
}
Invoke-StartupStep 'Ollama' (Join-Path $rootDir 'Start-Ollama.ps1')
Invoke-StartupStep 'Voice Desk' (Join-Path $rootDir 'Start-VoiceDesk.ps1')
Write-StartupLog 'Voice Desk startup finished'
