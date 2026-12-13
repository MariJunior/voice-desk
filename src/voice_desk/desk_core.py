"""Durable, choice-driven queue. Standard library only; shared by all venvs."""
import ctypes
import hashlib
import ipaddress
import json
import os
import sqlite3
import time
from urllib.parse import urlsplit
from pathlib import Path

ROOT = Path(os.environ.get('VOICE_DESK_ROOT', Path(__file__).resolve().parent))
DB = ROOT / 'state' / 'desk.sqlite3'
AUDIO_EXTENSIONS = {'.aac', '.flac', '.m4a', '.mp3', '.ogg', '.opus', '.wav', '.wma'}
VIDEO_EXTENSIONS = {'.avi', '.m4v', '.mkv', '.mov', '.mp4', '.mts', '.ts', '.webm'}
EXTENSIONS = AUDIO_EXTENSIONS | VIDEO_EXTENSIONS

class ClosingConnection(sqlite3.Connection):
    def __exit__(self, *args):
        try:
            return super().__exit__(*args)
        finally:
            self.close()

def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=20, factory=ClosingConnection)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA journal_mode=WAL')
    db.executescript('''CREATE TABLE IF NOT EXISTS jobs (
      id INTEGER PRIMARY KEY, fingerprint TEXT UNIQUE, source TEXT, status TEXT,
      engine TEXT, summary INTEGER DEFAULT 0, speakers INTEGER DEFAULT 0,
      stage TEXT DEFAULT '', progress REAL, output TEXT DEFAULT '', error TEXT DEFAULT '',
      created REAL, started REAL, updated REAL);
      CREATE TABLE IF NOT EXISTS service (key TEXT PRIMARY KEY, value TEXT);
      CREATE TABLE IF NOT EXISTS url_imports (
        id INTEGER PRIMARY KEY, url TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
        title TEXT DEFAULT '', site TEXT DEFAULT '', author TEXT DEFAULT '', published TEXT DEFAULT '',
        duration REAL, progress REAL, stage TEXT DEFAULT '', downloaded TEXT DEFAULT '',
        error TEXT DEFAULT '', created REAL, updated REAL);''')
    columns = {row[1] for row in db.execute('PRAGMA table_info(jobs)')}
    migrations = {
        'position': 'REAL',
        'source_kind': "TEXT DEFAULT 'local'",
        'source_title': "TEXT DEFAULT ''",
        'origin_url': "TEXT DEFAULT ''",
        'metadata_json': "TEXT DEFAULT ''",
        'asr_profile': "TEXT DEFAULT ''",
        'summary_model': "TEXT DEFAULT ''",
    }
    for column, declaration in migrations.items():
        if column in columns:
            continue
        try:
            db.execute(f'ALTER TABLE jobs ADD COLUMN {column} {declaration}')
            db.commit()
        except sqlite3.OperationalError:
            if column not in {r[1] for r in db.execute('PRAGMA table_info(jobs)')}:
                raise
    return db

def update(job_id, **fields):
    allowed = {'status','engine','summary','speakers','stage','progress','output','error','started'}
    if not set(fields) <= allowed:
        raise ValueError('Unknown field')
    fields['updated'] = time.time()
    with connect() as db:
        db.execute('UPDATE jobs SET '+','.join(f'{k}=?' for k in fields)+' WHERE id=?', [*fields.values(), job_id])

def jobs():
    with connect() as db:
        return [dict(r) for r in db.execute("SELECT * FROM jobs ORDER BY CASE WHEN status='running' THEN 0 WHEN status IN ('draft','queued') THEN 1 WHEN status IN ('waiting','deferred') THEN 2 ELSE 3 END, COALESCE(position,id*1024),id")]

def job_title(job):
    return job.get('source_title') or Path(job['source']).stem

def register_source(path, metadata=None):
    """Add a stable local file to the queue and retain optional URL metadata."""
    path = Path(path).resolve()
    metadata = dict(metadata or {})
    fp = fingerprint(path)
    source_kind = metadata.get('source_kind') or ('video' if path.suffix.lower() in VIDEO_EXTENSIONS else 'local')
    title = str(metadata.get('title') or '')
    origin_url = str(metadata.get('webpage_url') or metadata.get('original_url') or '')
    encoded = json.dumps(metadata, ensure_ascii=False) if metadata else ''
    now = time.time()
    with connect() as db:
        cur = db.execute(
            "INSERT OR IGNORE INTO jobs(fingerprint,source,status,output,stage,created,updated,source_kind,source_title,origin_url,metadata_json) VALUES (?,?, 'waiting','','Выберите режим',?,?,?,?,?,?)",
            (fp, str(path), now, now, source_kind, title, origin_url, encoded),
        )
        if not cur.rowcount:
            row = db.execute('SELECT id FROM jobs WHERE fingerprint=?', (fp,)).fetchone()
            return row['id'], False
        return cur.lastrowid, True

def validate_url(url):
    url = str(url).strip()
    if len(url) > 4096:
        raise ValueError('Ссылка слишком длинная')
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('Нужна обычная публичная ссылка http:// или https://')
    if parsed.hostname.lower() == 'localhost':
        raise ValueError('Локальные адреса не поддерживаются')
    try:
        address = ipaddress.ip_address(parsed.hostname)
    except ValueError:
        address = None
    if address and not address.is_global:
        raise ValueError('Локальные и служебные IP-адреса не поддерживаются')
    return url

def add_url_import(url):
    url = validate_url(url)
    now = time.time()
    with connect() as db:
        row = db.execute('SELECT * FROM url_imports WHERE url=? ORDER BY id DESC LIMIT 1', (url,)).fetchone()
        if row and row['status'] in ('queued','probing','downloading'):
            return row['id'], row['status']
        if row and row['status'] in ('error','interrupted'):
            db.execute("UPDATE url_imports SET status='queued',stage='Повторная попытка',progress=NULL,error='',updated=? WHERE id=?", (now,row['id']))
            return row['id'], 'queued'
        if row and row['status'] == 'done':
            if row['downloaded'] and Path(row['downloaded']).is_file():
                return row['id'], 'done'
            db.execute("UPDATE url_imports SET status='queued',stage='Файл удалён — загружаю повторно',progress=NULL,error='',downloaded='',updated=? WHERE id=?", (now,row['id']))
            return row['id'], 'queued'
        cur = db.execute("INSERT INTO url_imports(url,status,stage,created,updated) VALUES (?,'queued','Ожидает загрузки',?,?)", (url,now,now))
        return cur.lastrowid, 'queued'

def url_imports(limit=5):
    with connect() as db:
        return [dict(row) for row in db.execute('SELECT * FROM url_imports ORDER BY CASE WHEN status IN (\'probing\',\'downloading\') THEN 0 WHEN status=\'queued\' THEN 1 WHEN status IN (\'error\',\'interrupted\') THEN 2 ELSE 3 END, id DESC LIMIT ?', (limit,))]

def update_url_import(import_id, **fields):
    allowed = {'status','title','site','author','published','duration','progress','stage','downloaded','error'}
    if not set(fields) <= allowed:
        raise ValueError('Unknown URL import field')
    fields['updated'] = time.time()
    with connect() as db:
        db.execute('UPDATE url_imports SET '+','.join(f'{key}=?' for key in fields)+' WHERE id=?', [*fields.values(),import_id])

def recover_url_imports():
    with connect() as db:
        return db.execute("UPDATE url_imports SET status='queued',stage='Возобновление загрузки после перезапуска',progress=NULL,updated=? WHERE status IN ('probing','downloading')", (time.time(),)).rowcount

def next_url_import():
    with connect() as db:
        row = db.execute("SELECT id FROM url_imports WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
        return row['id'] if row else None

def choose(job_id, engine, summary=False, speakers=0, asr_profile=None, summary_model=None):
    if engine not in ('fast','whisperx') or not 0 <= speakers <= 20:
        raise ValueError('Invalid processing choice')
    if asr_profile is not None:
        from asr_profiles import PROFILES
        if asr_profile not in PROFILES:
            raise ValueError('Unknown ASR profile')
    if summary_model is not None and summary_model not in ('qwen3.5:9b','qwen3.5:4b'):
        raise ValueError('Unknown summary model')
    with connect() as db:
        db.execute("UPDATE jobs SET engine=?,summary=?,speakers=?,asr_profile=COALESCE(?,asr_profile),summary_model=COALESCE(?,summary_model),status='draft',error='',stage='Выбрано — нажмите Запустить очередь',updated=? WHERE id=? AND status IN ('waiting','deferred','error','interrupted','draft')",
                   (engine,int(summary),speakers,asr_profile,summary_model,time.time(),job_id))

def start_queue():
    with connect() as db:
        cur=db.execute("UPDATE jobs SET status='queued',stage='В очереди',updated=? WHERE status='draft' AND engine IN ('fast','whisperx')",(time.time(),))
        return cur.rowcount

def resume(job_id):
    """Queue a failed/interrupted job without changing its saved recipe."""
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute("SELECT * FROM jobs WHERE id=? AND status IN ('error','interrupted')", (job_id,)).fetchone()
        if not row:
            raise ValueError('Эту задачу сейчас нельзя продолжить')
        source = Path(row['source'])
        if not source.is_file():
            raise FileNotFoundError('Исходная аудиозапись удалена или перемещена')
        if fingerprint(source) != row['fingerprint']:
            raise RuntimeError('Исходная запись изменилась. Дождитесь отдельной карточки новой версии.')
        if row['engine'] not in ('fast', 'whisperx'):
            raise RuntimeError('У задачи не сохранился режим. Нажмите «Сменить режим».')
        db.execute("UPDATE jobs SET status='queued',error='',stage='Возобновление с последней контрольной точки',progress=NULL,updated=? WHERE id=?",
                   (time.time(), job_id))

def reset_mode(job_id):
    with connect() as db:
        db.execute("UPDATE jobs SET status='waiting',error='',stage='Выберите новый режим',progress=NULL,updated=? WHERE id=? AND status IN ('done','error','interrupted')",
                   (time.time(), job_id))

def defer(job_id):
    with connect() as db:
        db.execute("UPDATE jobs SET status='deferred',stage='Не выбрано',updated=? WHERE id=? AND status IN ('waiting','draft','deferred','queued','error','interrupted')",(time.time(),job_id))

def move(job_id, direction):
    if direction not in (-1,1):
        raise ValueError('Invalid direction')
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        rows=db.execute("SELECT id FROM jobs WHERE status IN ('draft','queued') ORDER BY COALESCE(position,id*1024),id").fetchall()
        ids=[r[0] for r in rows]
        if job_id not in ids:
            return
        index=ids.index(job_id)
        other=index+direction
        if not 0<=other<len(ids):
            return
        ids[index],ids[other]=ids[other],ids[index]
        for rank,ident in enumerate(ids,1):
            db.execute('UPDATE jobs SET position=? WHERE id=?',(rank,ident))

def fingerprint(path):
    st = path.stat()
    return hashlib.sha256(f'{path.resolve()}|{st.st_size}|{st.st_mtime_ns}'.encode()).hexdigest()

def reconcile():
    """Invalidate old file versions without deleting jobs or their outputs."""
    with connect() as db:
        for row in db.execute("SELECT * FROM jobs WHERE status NOT IN ('running','done')").fetchall():
            try:
                current=fingerprint(Path(row['source']))
            except FileNotFoundError:
                current=None
            except OSError:
                continue
            if current!=row['fingerprint']:
                state='missing' if current is None else 'superseded'
                db.execute('UPDATE jobs SET status=?,stage=?,updated=? WHERE id=? AND status!=?',
                           (state,'Файл удалён' if current is None else 'Заменён новой версией',time.time(),row['id'],'running'))
            elif row['status'] in ('missing','superseded'):
                db.execute("UPDATE jobs SET status='waiting',stage='Файл снова доступен — выберите режим' WHERE id=?",(row['id'],))

def setting(key, value=None):
    with connect() as db:
        if value is not None:
            db.execute('INSERT OR REPLACE INTO service VALUES (?,?)',(key,str(value)))
        row = db.execute('SELECT value FROM service WHERE key=?',(key,)).fetchone()
        return row[0] if row else ''

class Mutex:
    def __init__(self, name):
        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        self.api.CreateMutexW.argtypes = [ctypes.c_void_p,ctypes.c_bool,ctypes.c_wchar_p]
        self.api.CreateMutexW.restype = ctypes.c_void_p
        self.api.CloseHandle.argtypes = [ctypes.c_void_p]
        self.handle = self.api.CreateMutexW(None,False,'Local\\'+name)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.acquired = ctypes.get_last_error() != 183
    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None

def legacy_active():
    for name in ('VoiceTranscriberWatcher','VoiceTranscriberSummaryWatcher'):
        lock = Mutex(name)
        active = not lock.acquired
        lock.close()
        if active:
            return True
    return False

class Scanner:
    def __init__(self, stable_seconds=30):
        self.seen = {}
        self.stable_seconds = stable_seconds
    def scan(self):
        reconcile()
        added = 0
        inbox = ROOT/'incoming'
        inbox.mkdir(exist_ok=True)
        for path in inbox.rglob('*'):
            if not path.is_file() or path.suffix.lower() not in EXTENSIONS or any(p.startswith('.') for p in path.relative_to(inbox).parts):
                continue
            try:
                st = path.stat()
                signature = (st.st_size,st.st_mtime_ns)
                prior = self.seen.get(str(path))
                if not prior or prior[0] != signature:
                    self.seen[str(path)] = (signature,time.monotonic())
                    continue
                if st.st_size == 0 or time.monotonic()-prior[1] < self.stable_seconds:
                    continue
                # Syncthing publishes complete files via rename; manual copies must also be quiescent.
                with path.open('rb') as stream:
                    stream.read(1)
                _, created = register_source(path)
                if created:
                    added += 1
            except (OSError,sqlite3.Error):
                continue
        return added
