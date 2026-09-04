"""Runs separately from the terminal. No model work without a persisted choice."""
import subprocess
import time
import traceback
from desk_core import ROOT, Mutex, Scanner, connect, legacy_active, setting, update

def open_panel():
    subprocess.Popen([str(ROOT/'.tui-venv/Scripts/python.exe'),str(ROOT/'desk_launch.py')], creationflags=subprocess.CREATE_NO_WINDOW)

def main():
    lock = Mutex('VoiceDeskService')
    if not lock.acquired:
        return
    scanner = Scanner()
    # A worker may outlive a dispatcher crash. Do not duplicate it.
    worker_lock = Mutex('VoiceDeskWorker')
    engine_lock = Mutex('VoiceDeskEngine')
    if worker_lock.acquired and engine_lock.acquired:
        with connect() as db:
            db.execute("UPDATE jobs SET status='interrupted',stage='Прервано — выберите режим для повтора' WHERE status='running'")
    worker_lock.close()
    engine_lock.close()
    child = None
    if any(r['status'] in ('waiting','draft') for r in __import__('desk_core').jobs()):
        open_panel()
    while True:
        try:
            setting('heartbeat',time.time())
            blocked = legacy_active()
            setting('message','Закройте старые окна Voice Transcriber и Meeting Summary после завершения их работы.' if blocked else 'Наблюдение за incoming активно • задания запускаются только после вашего выбора')
            if scanner.scan():
                open_panel()
            if child is not None and child.poll() is not None:
                child = None
            probe = Mutex('VoiceDeskWorker')
            engine_probe = Mutex('VoiceDeskEngine')
            idle = probe.acquired and engine_probe.acquired
            probe.close()
            engine_probe.close()
            if idle and child is None and not blocked:
                with connect() as db:
                    db.execute("UPDATE jobs SET status='interrupted',stage='Прервано — можно повторить' WHERE status='running'")
                    row = db.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY COALESCE(position,id*1024),id LIMIT 1").fetchone()
                if row:
                    log = ROOT/'logs'/'desk-worker.log'
                    log.parent.mkdir(exist_ok=True)
                    with log.open('a',encoding='utf-8') as output:
                        child = subprocess.Popen([str(ROOT/'.tui-venv/Scripts/python.exe'),str(ROOT/'desk_worker.py'),str(row[0])],stdout=output,stderr=output,creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception:
            setting('message','Ошибка наблюдателя: см. logs/desk-service.log')
            traceback.print_exc()
        time.sleep(3)

if __name__ == '__main__':
    main()
