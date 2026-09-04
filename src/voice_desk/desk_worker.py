import json
import subprocess
import sys
import time
import traceback
from desk_core import ROOT, Mutex, connect, fingerprint, update

def main(job_id):
    lock = Mutex('VoiceDeskWorker')
    if not lock.acquired:
        return
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        job = db.execute("SELECT * FROM jobs WHERE id=? AND status='queued'",(job_id,)).fetchone()
        if not job:
            return
        job = dict(job)
        db.execute("UPDATE jobs SET status='running',started=?,updated=? WHERE id=?",(time.time(),time.time(),job_id))
    try:
        from pathlib import Path
        if fingerprint(Path(job['source'])) != job['fingerprint']:
            raise RuntimeError('Файл изменился после добавления в очередь. Дождитесь новой карточки файла.')
        if job['engine'] not in ('fast','whisperx') or (job['summary'] and job['engine']!='whisperx'):
            raise RuntimeError('Недопустимый режим обработки')
        env = '.whisperx-venv' if job['engine']=='whisperx' else '.venv'
        log_path = ROOT/'logs'/f'job-{job_id}.log'
        log_path.parent.mkdir(exist_ok=True)
        with log_path.open('a',encoding='utf-8') as log:
            result = subprocess.run([str(ROOT/env/'Scripts/python.exe'),'-u',str(ROOT/'desk_engine.py'),str(job_id)],stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            raise RuntimeError(f'Этап завершился с кодом {result.returncode}. Подробности: {log_path}')
        update(job_id,status='done',stage='Готово',progress=100)
    except Exception as exc:
        update(job_id,status='error',error=str(exc),stage='Нужна проверка',progress=None)
        traceback.print_exc()

if __name__ == '__main__':
    main(int(sys.argv[1]))
