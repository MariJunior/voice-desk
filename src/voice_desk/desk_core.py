"""Durable, choice-driven queue. Standard library only; shared by all venvs."""
import ctypes
import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

ROOT = Path(os.environ.get('VOICE_DESK_ROOT', Path(__file__).resolve().parent))
DB = ROOT / 'state' / 'desk.sqlite3'
EXTENSIONS = {'.aac', '.flac', '.m4a', '.mp3', '.mp4', '.ogg', '.opus', '.wav', '.webm', '.wma'}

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
      CREATE TABLE IF NOT EXISTS service (key TEXT PRIMARY KEY, value TEXT);''')
    columns = {row[1] for row in db.execute('PRAGMA table_info(jobs)')}
    if 'position' not in columns:
        try:
            db.execute('ALTER TABLE jobs ADD COLUMN position REAL')
            db.commit()
        except sqlite3.OperationalError:
            if 'position' not in {r[1] for r in db.execute('PRAGMA table_info(jobs)')}:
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

def choose(job_id, engine, summary=False, speakers=0):
    if engine not in ('fast','whisperx') or (summary and engine != 'whisperx') or not 0 <= speakers <= 20:
        raise ValueError('Invalid processing choice')
    with connect() as db:
        db.execute("UPDATE jobs SET engine=?,summary=?,speakers=?,status='draft',error='',stage='Выбрано — нажмите Запустить очередь',updated=? WHERE id=? AND status IN ('waiting','deferred','error','interrupted','draft')",
                   (engine,int(summary),speakers,time.time(),job_id))

def start_queue():
    with connect() as db:
        cur=db.execute("UPDATE jobs SET status='queued',stage='В очереди',updated=? WHERE status='draft' AND engine IN ('fast','whisperx') AND (summary=0 OR engine='whisperx')",(time.time(),))
        return cur.rowcount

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
    def __init__(self, name, global_name=False):
        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        self.api.CreateMutexW.argtypes = [ctypes.c_void_p,ctypes.c_bool,ctypes.c_wchar_p]
        self.api.CreateMutexW.restype = ctypes.c_void_p
        self.api.CloseHandle.argtypes = [ctypes.c_void_p]
        namespace='' if global_name else hashlib.sha256(str(ROOT.resolve()).lower().encode()).hexdigest()[:12]+'-'
        self.handle = self.api.CreateMutexW(None,False,'Local\\'+namespace+name)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.acquired = ctypes.get_last_error() != 183
    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None

def legacy_active():
    for name in ('VoiceTranscriberWatcher','VoiceTranscriberSummaryWatcher'):
        lock = Mutex(name, global_name=True)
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
                fp = fingerprint(path)
                status, output = 'waiting', ''
                old = ROOT/'state'/'processed.sqlite3'
                if old.exists():
                    with sqlite3.connect(old, factory=ClosingConnection) as legacy:
                        row = legacy.execute('SELECT output FROM processed WHERE fingerprint=?',(fp,)).fetchone()
                        if row and Path(row[0]).exists():
                            status, output = 'done', row[0]
                with connect() as db:
                    cur = db.execute('INSERT OR IGNORE INTO jobs(fingerprint,source,status,output,stage,created,updated) VALUES (?,?,?,?,?,?,?)',
                                     (fp,str(path),status,output,'Ранее обработан' if status=='done' else 'Выберите режим',time.time(),time.time()))
                    if cur.rowcount and status == 'waiting':
                        added += 1
            except (OSError,sqlite3.Error):
                continue
        return added
