[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$InstallDir,
    [switch]$Apply
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'RuntimeFiles.ps1')
$root = (Get-Item -LiteralPath $InstallDir).FullName
foreach ($marker in 'config.json', 'desk_core.py', '.tui-venv\Scripts\python.exe') {
    if (-not (Test-Path -LiteralPath (Join-Path $root $marker) -PathType Leaf)) {
        throw "Expected an existing Voice Desk installation. Missing $marker in $root"
    }
}

function Get-CodeChanges {
    foreach ($source in Get-VoiceDeskFiles) {
        $targetName = $source.Name
        if ($targetName -eq 'Open-VoiceDesk.cmd' -and
            !(Test-Path -LiteralPath (Join-Path $root $targetName)) -and
            (Test-Path -LiteralPath (Join-Path $root 'Открыть-панель.cmd') -PathType Leaf)) {
            $targetName = 'Открыть-панель.cmd'
        }
        $path = Join-Path $root $targetName
        if (Test-Path -LiteralPath $path) {
            $item = Get-Item -LiteralPath $path -Force
            if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                throw "Expected a regular file: $path"
            }
            $before = [IO.File]::ReadAllText($path).Replace([string][char]13, '')
            $after = [IO.File]::ReadAllText($source.FullName).Replace([string][char]13, '')
            if ([string]::Equals($before, $after, [StringComparison]::Ordinal)) { continue }
            $action = 'Replace'
        } else {
            $action = 'Add'
        }
        [pscustomobject]@{ Action=$action; Name=$targetName; Source=$source.FullName; Target=$path }
    }
}

$locks = @()
try {
    if ($Apply) {
        # Reserve the same names that the service and its children check at startup.
        foreach ($name in 'VoiceDeskUpdate','VoiceDeskService','VoiceDeskLaunch','VoiceDeskUI',
                         'VoiceDeskWorker','VoiceDeskMediaImporter','VoiceDeskEngine',
                         'VoiceTranscriberWatcher','VoiceTranscriberSummaryWatcher') {
            $created = $false
            $locks += [Threading.Mutex]::new($false, "Local\$name", [ref]$created)
            if (-not $created) { throw "$name is running. Close Voice Desk before applying code." }
        }
    }
    $changes = @(Get-CodeChanges)
    if (!$changes.Count) { Write-Output 'Runtime code is up to date.'; return }
    $changes | Select-Object Action, Name
    if (!$Apply) { Write-Output 'Preview only. Use -Apply when Voice Desk is stopped.'; return }

    $backup = Join-Path $root ('maintenance\code-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
    New-Item -ItemType Directory -Path $backup | Out-Null
    Write-Output "Backup: $backup"
    foreach ($file in $changes) {
        if ($file.Action -eq 'Replace') {
            [IO.File]::Copy($file.Target, (Join-Path $backup $file.Name))
        }
    }
    $written = @()
    try {
        foreach ($file in $changes) {
            if ($file.Action -eq 'Replace') {
                $written += $file
                [IO.File]::Copy($file.Source, $file.Target, $true)
            } else {
                [IO.File]::Copy($file.Source, $file.Target)
                $written += $file
            }
        }
        if (@(Get-CodeChanges).Count) { throw 'Code verification failed.' }
    } catch {
        $failure = $_
        foreach ($file in $written) {
            try {
                if ($file.Action -eq 'Replace') {
                    [IO.File]::Copy((Join-Path $backup $file.Name), $file.Target, $true)
                } elseif ((Get-FileHash -LiteralPath $file.Target).Hash -eq (Get-FileHash -LiteralPath $file.Source).Hash) {
                    Remove-Item -LiteralPath $file.Target
                }
            } catch { Write-Warning "Check $($file.Target) against $backup. $_" }
        }
        throw $failure
    }
    Write-Output 'Runtime code verified.'
} finally {
    foreach ($lock in $locks) { $lock.Dispose() }
}
