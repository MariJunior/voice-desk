"""Explicit visible console, even when called from a hidden background watcher."""
import os
import ctypes
from ctypes import wintypes
import subprocess
import sys
import time
from desk_core import ROOT, Mutex, setting

def raise_panel_window():
    """Make the TUI noticeable without stealing the user's keyboard focus."""
    try:
        handle = int(setting('ui_window') or 0)
        if not handle:
            return False
        user32 = ctypes.windll.user32
        user32.ShowWindowAsync.argtypes = (wintypes.HWND, ctypes.c_int)
        user32.SetWindowPos.argtypes = (
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        )
        hwnd = wintypes.HWND(handle)
        flags = 0x0001 | 0x0002 | 0x0040  # NOSIZE | NOMOVE | SHOWWINDOW
        user32.ShowWindowAsync(hwnd, 9)  # SW_RESTORE
        user32.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, 0, 0, flags)
        time.sleep(.15)
        user32.SetWindowPos(hwnd, wintypes.HWND(-2), 0, 0, 0, 0, flags)
        return True
    except (OSError, TypeError, ValueError):
        return False

def main():
    restart = '--restart' in sys.argv
    launch=Mutex('VoiceDeskLaunch')
    if not launch.acquired:
        return
    probe=Mutex('VoiceDeskUI')
    exists=not probe.acquired
    probe.close()
    setting('attention',time.time())
    if exists and restart:
        # A background/hidden TUI cannot reliably bring its Windows Terminal host
        # to the foreground. Ask it to exit, then create a fresh visible tab.
        setting('ui_restart',time.time())
        for _ in range(80):
            time.sleep(.1)
            probe=Mutex('VoiceDeskUI')
            exists=not probe.acquired
            probe.close()
            if not exists:
                break
    if exists:
        if raise_panel_window():
            setting('launch_error','')
        else:
            setting('launch_error','Панель работает, но Windows не позволила показать её окно.')
        return
    startup=subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow=1
    # Shell activation resolves the packaged Terminal app rather than inheriting a hidden console.
    system=os.path.join(os.environ['SystemRoot'],'System32')
    terminal=os.path.join(os.environ['LOCALAPPDATA'],'Microsoft','WindowsApps','Microsoft.WindowsTerminal_8wekyb3d8bbwe','wt.exe')
    # A new recording must be noticeable even when another Terminal window is
    # minimized or lives on a different virtual desktop. Open a dedicated
    # window instead of silently adding a tab to the first existing window.
    args=subprocess.list2cmdline(['-w','new','new-tab','--title','Voice Desk','powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(ROOT/'Run-VoiceDesk.ps1')])
    try:
        os.startfile(terminal,arguments=args,cwd=str(ROOT),show_cmd=1)
    except OSError as exc:
        # Store aliases can be inaccessible to a background launcher. Windows
        # still routes a new console through the user's configured terminal.
        setting('launch_error',f'Windows Terminal alias unavailable, using console fallback: {exc}')
        subprocess.Popen([
            os.path.join(system,'WindowsPowerShell','v1.0','powershell.exe'),
            '-NoProfile','-ExecutionPolicy','Bypass','-File',str(ROOT/'Run-VoiceDesk.ps1')
        ],cwd=str(ROOT),creationflags=subprocess.CREATE_NEW_CONSOLE)
    for _ in range(50):
        probe=Mutex('VoiceDeskUI')
        ready=not probe.acquired
        probe.close()
        if ready:
            raise_panel_window()
            setting('launch_error','')
            return
        time.sleep(.1)
    setting('launch_error','Панель не подтвердила запуск. Откройте Открыть-панель.cmd вручную.')

if __name__=='__main__': main()
