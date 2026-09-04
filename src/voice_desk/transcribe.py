from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import sqlite3
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from faster_whisper import WhisperModel


ROOT = Path(__file__).resolve().parent
INBOX = ROOT / "incoming"
OUTBOX = ROOT / "transcripts"
STATE = ROOT / "state" / "processed.sqlite3"
CONFIG = ROOT / "config.json"
SUPPORTED = {".aac", ".flac", ".m4a", ".mp3", ".mp4", ".ogg", ".opus", ".wav", ".webm", ".wma"}
WATCH_MUTEX = None


def acquire_watch_mutex() -> bool:
    global WATCH_MUTEX
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.CreateMutexW(None, False, "Local\\VoiceTranscriberWatcher")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return False
    WATCH_MUTEX = handle
    return True


@dataclass
class Settings:
    model: str = "small"
    language: str | None = "ru"
    device: str = "cpu"
    compute_type: str = "int8"
    beam_size: int = 5
    vad_filter: bool = True
    poll_seconds: int = 10
    stable_seconds: int = 15


def load_settings() -> Settings:
    if not CONFIG.exists():
        return Settings()
    return Settings(**json.loads(CONFIG.read_text(encoding="utf-8")))


def ensure_dirs() -> None:
    for path in (INBOX, OUTBOX, STATE.parent, ROOT / "logs"):
        path.mkdir(parents=True, exist_ok=True)


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(STATE)
    db.execute("CREATE TABLE IF NOT EXISTS processed (fingerprint TEXT PRIMARY KEY, source TEXT, output TEXT, finished_at TEXT)")
    return db


def fingerprint(path: Path) -> str:
    stat = path.stat()
    raw = f"{path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}".encode()
    return hashlib.sha256(raw).hexdigest()


def timestamp(seconds: float) -> str:
    total = max(0, round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def safe_name(path: Path) -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    cleaned = "".join(c if c.isalnum() or c in " ._-" else "_" for c in path.stem).strip(" .")
    return f"{stamp} - {cleaned or 'recording'}"


def write_outputs(source: Path, info, segments, elapsed: float) -> Path:
    folder = OUTBOX / safe_name(source)
    folder.mkdir(parents=True, exist_ok=False)
    rows = []
    full_text = []
    for segment in segments:
        text = segment.text.strip()
        if not text:
            continue
        rows.append({"start": segment.start, "end": segment.end, "text": text})
        full_text.append(text)

    language = getattr(info, "language", None) or "unknown"
    probability = getattr(info, "language_probability", None)
    duration = getattr(info, "duration", None)
    meta = {
        "source": str(source.resolve()),
        "language": language,
        "language_probability": probability,
        "audio_duration_seconds": duration,
        "processing_seconds": round(elapsed, 2),
        "created_at": datetime.now().astimezone().isoformat(),
    }
    header = [
        f"# {source.stem}", "", f"- Язык: `{language}`",
        f"- Исходный файл: `{source.name}`",
        f"- Создано: {meta['created_at']}", "", "## Транскрипт", "",
    ]
    paragraphs = [f"**[{timestamp(row['start'])}]** {row['text']}" for row in rows]
    (folder / "transcript.md").write_text("\n".join(header + paragraphs) + "\n", encoding="utf-8")
    (folder / "transcript.txt").write_text(" ".join(full_text) + "\n", encoding="utf-8")
    (folder / "transcript.json").write_text(json.dumps({"metadata": meta, "segments": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    return folder


def transcribe(model: WhisperModel, source: Path, settings: Settings, db: sqlite3.Connection, force: bool = False) -> Path | None:
    source = source.resolve()
    if not source.is_file() or source.suffix.lower() not in SUPPORTED:
        raise ValueError(f"Неподдерживаемый аудио/видеофайл: {source}")
    mark = fingerprint(source)
    if not force and db.execute("SELECT 1 FROM processed WHERE fingerprint=?", (mark,)).fetchone():
        print(f"Уже обработан: {source.name}")
        return None
    print(f"Распознаю: {source}")
    started = time.monotonic()
    segments, info = model.transcribe(
        str(source), language=settings.language, beam_size=settings.beam_size,
        vad_filter=settings.vad_filter, condition_on_previous_text=True,
    )
    output = write_outputs(source, info, segments, time.monotonic() - started)
    db.execute("INSERT OR REPLACE INTO processed VALUES (?, ?, ?, ?)", (mark, str(source), str(output), datetime.now().astimezone().isoformat()))
    db.commit()
    print(f"Готово: {output / 'transcript.md'}")
    return output


def candidates() -> list[Path]:
    return sorted((p for p in INBOX.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED), key=lambda p: p.stat().st_mtime)


def stable(path: Path, seconds: int) -> bool:
    try:
        return time.time() - path.stat().st_mtime >= seconds
    except FileNotFoundError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Локальная транскрибация Faster-Whisper")
    parser.add_argument("files", nargs="*", type=Path, help="Файлы для ручной обработки")
    parser.add_argument("--watch", action="store_true", help="Постоянно следить за папкой incoming")
    parser.add_argument("--scan", action="store_true", help="Обработать готовые файлы в incoming и завершить")
    parser.add_argument("--force", action="store_true", help="Повторно обработать уже известный файл")
    args = parser.parse_args()
    if args.watch and (ROOT / 'voice_desk.py').exists():
        import subprocess
        subprocess.Popen(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(ROOT / 'Start-VoiceDesk.ps1')], creationflags=subprocess.CREATE_NO_WINDOW)
        print('Voice Desk handles incoming files now. Open the Voice Desk panel to choose a mode.')
        return 0
    if args.watch and not acquire_watch_mutex():
        print("Наблюдение уже запущено; вторая копия не требуется.")
        return 0
    ensure_dirs()
    settings = load_settings()
    db = connect()
    print(f"Загружаю модель {settings.model} ({settings.device}/{settings.compute_type})...")
    model = WhisperModel(settings.model, device=settings.device, compute_type=settings.compute_type, download_root=str(ROOT / "models"))

    def scan() -> None:
        for path in candidates():
            if stable(path, settings.stable_seconds):
                try:
                    transcribe(model, path, settings, db, args.force)
                except Exception as exc:
                    print(f"Ошибка для {path.name}: {exc}", file=sys.stderr)

    for path in args.files:
        transcribe(model, path, settings, db, args.force)
    if args.scan:
        scan()
    if args.watch:
        print(f"Слежу за {INBOX}. Для остановки нажмите Ctrl+C.")
        try:
            while True:
                scan()
                time.sleep(settings.poll_seconds)
        except KeyboardInterrupt:
            print("Остановлено.")
    if not args.files and not args.scan and not args.watch:
        parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
