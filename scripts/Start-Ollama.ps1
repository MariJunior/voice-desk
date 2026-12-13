$ErrorActionPreference = 'Stop'
$configPath = Join-Path $PSScriptRoot 'summary-config.json'
$ollamaUrl = 'http://127.0.0.1:11434'
if (Test-Path -LiteralPath $configPath) {
    $configuredUrl = (Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json).ollama_url
    if ($configuredUrl) { $ollamaUrl = $configuredUrl.TrimEnd('/') }
}
$ollamaUri = [Uri]$ollamaUrl
$api = "$ollamaUrl/api/version"

function Test-OllamaReady {
    try {
        Invoke-RestMethod -Uri $api -Method Get -TimeoutSec 2 | Out-Null
        return $true
    } catch {
        return $false
    }
}

if (Test-OllamaReady) { return }

$installDir = Join-Path $env:LOCALAPPDATA 'Programs\Ollama'
$app = Join-Path $installDir 'ollama app.exe'
$cli = Join-Path $installDir 'ollama.exe'
if (Test-Path -LiteralPath $cli) {
    $logDir = Join-Path $PSScriptRoot 'logs'
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $previousHost = $env:OLLAMA_HOST
    try {
        $env:OLLAMA_HOST = $ollamaUri.Authority
        Start-Process -FilePath $cli -ArgumentList 'serve' -WorkingDirectory $installDir -WindowStyle Hidden `
            -RedirectStandardOutput (Join-Path $logDir 'ollama-server.log') `
            -RedirectStandardError (Join-Path $logDir 'ollama-server-error.log')
    } finally {
        $env:OLLAMA_HOST = $previousHost
    }
} elseif (Test-Path -LiteralPath $app) {
    Start-Process -FilePath $app -WorkingDirectory $installDir -WindowStyle Hidden
} else {
    throw "Ollama not found in $installDir"
}

$deadline = (Get-Date).AddSeconds(30)
while ((Get-Date) -lt $deadline) {
    if (Test-OllamaReady) { return }
    Start-Sleep -Seconds 1
}
throw 'Ollama API did not respond within 30 seconds.'
