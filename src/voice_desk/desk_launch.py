"""Explicit visible console, even when called from a hidden background watcher."""
import os
import subprocess
import time
from desk_core import ROOT, Mutex, setting

def main():
    launch=Mutex('VoiceDeskLaunch')
    if not launch.acquired:
        return
    probe=Mutex('VoiceDeskUI')
    exists=not probe.acquired
    probe.close()
    setting('attention',time.time())
    if exists:
        return
    startup=subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow=1
    # Shell activation resolves the packaged Terminal app rather than inheriting a hidden console.
    system=os.path.join(os.environ['SystemRoot'],'System32')
    terminal=os.path.join(os.environ['LOCALAPPDATA'],'Microsoft','WindowsApps','Microsoft.WindowsTerminal_8wekyb3d8bbwe','wt.exe')
    args=subprocess.list2cmdline(['-w','VoiceDesk','new-tab','--title','Voice Desk','powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(ROOT/'Run-VoiceDesk.ps1')])
    try:
        os.startfile(terminal,arguments=args,cwd=str(ROOT),show_cmd=1)
    except OSError as exc:
        setting('launch_error',f'Windows Terminal: {exc}')
        raise
    for _ in range(50):
        probe=Mutex('VoiceDeskUI')
        ready=not probe.acquired
        probe.close()
        if ready:
            setting('launch_error','')
            return
        time.sleep(.1)
    setting('launch_error','Панель не подтвердила запуск. Откройте Открыть-панель.cmd вручную.')

if __name__=='__main__': main()
