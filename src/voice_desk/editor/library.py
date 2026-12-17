"""Local result catalogue. Only editor.sqlite3 is writable."""
import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .api import EditorError

MEDIA = {".wav", ".mp3", ".m4a", ".ogg", ".opus", ".flac", ".aac", ".webm",
         ".mp4", ".mkv", ".mov", ".wma", ".avi", ".m4v"}
FOLDERS = ("transcripts", "whisperx-transcripts")


def read_jobs(root):
    path = root / "state/desk.sqlite3"
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=.2)) as db:
            db.row_factory = sqlite3.Row
            return {r["fingerprint"]: dict(r) for r in db.execute(
                "SELECT id, fingerprint, source, source_title, created FROM jobs")}
    except sqlite3.Error:
        return {}


def media_file(path):
    return path.suffix.lower() in MEDIA and path.is_file()


def resolve_audio(root, source, job, fingerprint, linked):
    if linked:
        path = Path(linked)
        if media_file(path):
            return path
    incoming = (root / "incoming").resolve()
    for name in (source, job.get("source")):
        if not name or str(name).startswith(("\\\\", "//")):
            continue
        path = Path(name)
        if not path.is_absolute():
            path = root / path
        if not path.resolve().is_relative_to(root) or not media_file(path):
            continue
        if fingerprint:
            stat = path.stat()
            # A junction can preserve the original spelling after moving a workspace.
            values = (f"{p}|{stat.st_size}|{stat.st_mtime_ns}" for p in (path, path.resolve()))
            if not any(hashlib.sha256(v.encode()).hexdigest() == fingerprint for v in values):
                continue
        if path.resolve().is_relative_to(incoming) or job.get("source") == str(path):
            return path
    if job and fingerprint:
        folder = root / "state/media-cache" / f"job-{job['id']}"
        try:
            meta = json.loads((folder / "audio-meta.json").read_bytes())
            audio = folder / "audio.flac"
            if meta.get("fingerprint") == fingerprint and audio.is_file() and audio.resolve().is_relative_to(root):
                return audio
        except (OSError, ValueError, AttributeError):
            pass
    return None


def normalize(data):
    segments = []
    for i, row in enumerate(data["segments"]):
        start, end = round(row["start"] * 1000), round(row["end"] * 1000)
        if not 0 <= start <= end or not isinstance(row["text"], str):
            raise ValueError()
        segments.append(dict(id=str(i), startMs=start, endMs=end,
                             text=row["text"], speaker=row.get("speaker")))
    if not segments:
        raise ValueError()
    return segments


class Library:
    def __init__(self, root):
        self.root = root.resolve(strict=True)
        self.database = self.root / "state/editor.sqlite3"
        self.paths = {}
        self.cache = {}

    def index(self):
        paths = {}
        for folder in FOLDERS:
            for path in (self.root / folder).glob("*/transcript.json"):
                if not path.resolve().is_relative_to(self.root):
                    continue
                relative = path.relative_to(self.root).as_posix()
                paths[hashlib.sha256(relative.encode()).hexdigest()] = path
        self.paths = paths

    def load(self, path, fresh=False):
        stat = path.stat()
        marker = stat.st_mtime_ns, stat.st_size
        if not fresh and self.cache.get(path, (None,))[0] == marker:
            return self.cache[path][1]
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8-sig"))
        if data.get("checkpoint_kind", "complete") != "complete":
            return None
        meta = data.get("metadata") or {}
        source = str(data.get("source") or meta.get("source") or "")
        segments = normalize(data)
        duration = meta.get("audio_duration_seconds")
        result = dict(digest=hashlib.sha256(raw).hexdigest(),
                      title=(data.get("source_metadata") or {}).get("title") or Path(source).stem or path.parent.name,
                      model=data.get("model") or meta.get("model"),
                      language=data.get("language") or meta.get("language"),
                      durationMs=round(duration * 1000) if duration else max(s["endMs"] for s in segments),
                      estimated=not duration, date=stat.st_mtime,
                      speakers=len({s["speaker"] for s in segments if s["speaker"]}),
                      fingerprint=data.get("fingerprint"), source=source, segments=segments)
        self.cache[path] = marker, result
        return result

    def scan(self, target=None):
        self.index()
        jobs = read_jobs(self.root)
        saved = {}
        links = {}
        if self.database.exists():
            with closing(sqlite3.connect(self.database.as_uri()+"?mode=ro", uri=True)) as db:
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "drafts" in tables:
                    saved = {k: (rev, json.loads(card)) for k, rev, card in db.execute(
                        "SELECT id, revision, card FROM drafts")}
                if "links" in tables:
                    links = dict(db.execute("SELECT id, path FROM links"))
        cards = []
        errors = 0
        for key, path in self.paths.items():
            try:
                item = self.load(path, fresh=bool(target))
                if not item:
                    continue
                doc_id = hashlib.sha256((key + item["digest"]).encode()).hexdigest()
                job = jobs.get(item["fingerprint"]) or {}
                audio = resolve_audio(self.root, item["source"], job, item["fingerprint"], links.get(doc_id))
                candidate = self.root / "incoming" / Path(item["source"]).name
                card = {k: item[k] for k in ("title", "model", "language", "date", "durationMs", "estimated", "speakers")}
                card.update(id=doc_id, folder=path.parent.name, date=job.get("created") or item["date"],
                            title=job.get("source_title") or item["title"],
                            summary=(path.parent / "summary.md").is_file(), audio=bool(audio),
                            candidate=not audio and media_file(candidate),
                            revision=saved.pop(doc_id, (0,))[0])
                cards.append(card)
                if target == doc_id:
                    return self.open(card, item["segments"], audio)
            except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError):
                errors += 1
        for key, (rev, card) in saved.items():
            card.update(archived=True, revision=rev, audio=False, candidate=False, summary=False)
            cards.append(card)
            if target == key:
                return self.open(card, None, None)
        if target:
            raise EditorError("conflict")
        return {"items": cards, "errors": errors}

    def open(self, card, segments, audio):
        if card["revision"]:
            with closing(sqlite3.connect(self.database.as_uri()+"?mode=ro", uri=True)) as db:
                rev, snapshot = db.execute("SELECT revision, snapshot FROM drafts WHERE id=?", (card["id"],)).fetchone()
                card["revision"] = rev
                segments = json.loads(snapshot)
        return dict(**card, segments=segments, mediaPath=str(audio) if audio else None)

    def request(self, method, params):
        if method == "hello":
            return {"version": 1}
        if method == "list":
            return self.scan()
        key = params["id"]
        doc = self.scan(key)
        if method == "open":
            return doc
        if doc.get("archived"):
            raise EditorError("conflict")
        with closing(sqlite3.connect(self.database, timeout=2)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if method == "link":
                path = Path(params["path"])
                if not media_file(path):
                    raise EditorError("invalidSource")
                db.execute("CREATE TABLE IF NOT EXISTS links(id TEXT PRIMARY KEY, path TEXT)")
                db.execute("INSERT OR REPLACE INTO links VALUES (?,?)", (key, str(path.resolve())))
                return True
            if method != "save":
                raise EditorError("invalid")
            db.execute("""CREATE TABLE IF NOT EXISTS drafts(
                id TEXT PRIMARY KEY, revision INTEGER, card TEXT, snapshot TEXT, updated REAL)""")
            revision = (db.execute("SELECT revision FROM drafts WHERE id=?", (key,)).fetchone() or (0,))[0]
            if revision != params["revision"] or revision != doc["revision"]:
                raise EditorError("conflict")
            doc.pop("mediaPath")
            segments = doc.pop("segments")
            for segment, text in zip(segments, params["texts"], strict=True):
                if not isinstance(text, str) or len(text) > 10000:
                    raise EditorError("invalid")
                segment["text"] = text
            db.execute("INSERT OR REPLACE INTO drafts VALUES (?,?,?,?,?)",
                       (key, revision+1, json.dumps(doc), json.dumps(segments), time.time()))
            return {"revision": revision+1}
