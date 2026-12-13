$ErrorActionPreference = 'Stop'
$created = $false
$guard = [System.Threading.Mutex]::new($false, 'Local\VoiceDeskService', [ref]$created)
$guard.Dispose()
if (-not $created) { exit 0 }
$rootDir = $PSScriptRoot
$python = Join-Path $rootDir '.tui-venv\Scripts\python.exe'
$service = Join-Path $rootDir 'desk_service.py'
$logDir = Join-Path $rootDir 'logs'
New-Item -ItemType Directory -Path $logDir -Force | Out-Null
Start-Process -FilePath $python -ArgumentList @('-u', ('"' + $service + '"')) -WorkingDirectory $rootDir -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDir 'desk-service.log') -RedirectStandardError (Join-Path $logDir 'desk-service-error.log')
