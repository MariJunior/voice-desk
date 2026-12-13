param([ValidateSet('quality','fast')][string]$Profile = 'quality')
$ErrorActionPreference = 'Stop'
$path = Join-Path $PSScriptRoot 'summary-config.json'
$config = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
$config.model = if ($Profile -eq 'quality') { 'qwen3.5:9b' } else { 'qwen3.5:4b' }
$text = $config | ConvertTo-Json -Depth 10
[System.IO.File]::WriteAllText($path, $text, [System.Text.UTF8Encoding]::new($false))
Write-Host "Summary model for new tasks: $($config.model)"
