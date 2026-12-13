import json
import subprocess
import sys
import time
import traceback
from pathlib import Path
from desk_core import ROOT, Mutex, connect, fingerprint, update

def friendly_failure(job_id, log_path):
    try:
        tail = log_path.read_text(encoding='utf-8', errors='replace')[-24000:]
    except OSError:
        tail = ''
    lowered = tail.lower()
    if 'speech not found' in lowered:
        return 'Silero VAD не обнаружил речь. Исходная запись сохранена. Проверьте звук или отключите vad в asr-config.json и смените профиль задачи.'
    if 'ollama reached its output limit' in lowered:
        return 'Ответ модели итогов оборвался по лимиту. Увеличьте num_predict или уменьшите chunk_characters в summary-config.json; затем нажмите «Продолжить».'
    with connect() as db:
        current = db.execute('SELECT output FROM jobs WHERE id=?', (job_id,)).fetchone()
    transcript_ready = bool(current and current['output'] and (Path(current['output'])/'transcript.json').is_file())
    if 'winerror 10061' in lowered or 'connection refused' in lowered or 'ollama недоступна' in lowered:
        saved = ' Готовая транскрипция сохранена; повторное распознавание не потребуется.' if transcript_ready else ''
        return 'Ollama недоступна. Запустите Ollama и нажмите «Продолжить».' + saved
    if 'out of memory' in lowered or 'cannot allocate memory' in lowered:
        return 'Не хватило оперативной памяти. Закройте тяжёлые приложения и нажмите «Продолжить».'
    if 'no space left' in lowered or 'not enough space' in lowered or 'disk full' in lowered:
        return 'На диске закончилось место. Освободите место и нажмите «Продолжить».'
    if 'hugging face' in lowered and ('token' in lowered or 'auth' in lowered):
        return 'WhisperX не видит авторизацию Hugging Face. Проверьте hf auth whoami и нажмите «Продолжить».'
    if 'invalid data found' in lowered or 'could not open input' in lowered:
        return 'Не удалось прочитать аудиофайл. Проверьте, воспроизводится ли он, затем попробуйте продолжить.'
    if 'не смог извлечь аудиодорожку' in lowered or 'matches no streams' in lowered:
        return 'В видео не найдена читаемая аудиодорожка. Проверьте файл и откройте журнал задачи.'
    if ('winerror 5' in lowered or 'permissionerror' in lowered) and ('load_audio' in lowered or 'ffmpeg' in lowered):
        return 'Windows запретила запуск FFmpeg. Voice Desk проверит явный путь при следующем продолжении; если ошибка повторится, откройте журнал.'
    return f'Обработка остановилась. Уже законченные этапы сохранены. Нажмите «Продолжить»; технический журнал: {log_path}'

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
        if fingerprint(Path(job['source'])) != job['fingerprint']:
            raise RuntimeError('Файл изменился после добавления в очередь. Дождитесь новой карточки файла.')
        if job['engine'] not in ('fast','whisperx'):
            raise RuntimeError('Недопустимый режим обработки')
        env = '.whisperx-venv' if job['engine']=='whisperx' else '.venv'
        log_path = ROOT/'logs'/f'job-{job_id}.log'
        log_path.parent.mkdir(exist_ok=True)
        with log_path.open('a',encoding='utf-8') as log:
            log.write(f'\n=== Запуск/возобновление {time.strftime("%Y-%m-%d %H:%M:%S")} ===\n')
            result = subprocess.run([str(ROOT/env/'Scripts/python.exe'),'-u',str(ROOT/'desk_engine.py'),str(job_id)],stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            raise RuntimeError(friendly_failure(job_id, log_path))
        update(job_id,status='done',stage='Готово',progress=100)
    except Exception as exc:
        update(job_id,status='error',error=str(exc),stage='Можно продолжить с сохранённой точки',progress=None)
        traceback.print_exc()

if __name__ == '__main__':
    main(int(sys.argv[1]))
