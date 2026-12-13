from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
WHISPERX_ROOT = ROOT / "whisperx-transcripts"
CONFIG = ROOT / "summary-config.json"
DEFAULT_CONFIG = {
    "model": "qwen3.5:4b",
    "ollama_url": "http://127.0.0.1:11434",
    "chunk_characters": 12000,
    "poll_seconds": 30,
    "request_timeout_seconds": 1800,
    "num_ctx": 16384,
    "temperature": 0.1,
    "num_predict": 4096,
    "keep_alive": 0,
    "synthesis_characters": 18000,
    "summary_schema_version": 3,
}
SUMMARY_MUTEX = None


def load_config() -> dict:
    config = dict(DEFAULT_CONFIG)
    if CONFIG.exists():
        config.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    return config


def acquire_mutex() -> bool:
    global SUMMARY_MUTEX
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.CreateMutexW(None, False, "Local\\VoiceTranscriberSummaryWatcher")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:
        kernel32.CloseHandle(handle)
        return False
    SUMMARY_MUTEX = handle
    return True


def request_json(url: str, payload: dict | None, timeout: int) -> dict:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="GET" if payload is None else "POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def ollama_ready(config: dict) -> bool:
    try:
        request_json(f"{config['ollama_url']}/api/version", None, 3)
        return True
    except Exception:
        return False


def ensure_ollama(config: dict, wait_seconds: int = 30) -> None:
    """Start the local Ollama server when possible, then wait until it answers."""
    if ollama_ready(config):
        return
    local = Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Ollama'
    candidates = [
        ([str(local / 'ollama.exe'), 'serve'], local / 'ollama.exe'),
        ([str(local / 'ollama app.exe')], local / 'ollama app.exe'),
    ]
    cli = shutil.which('ollama')
    if cli:
        candidates.append(([cli, 'serve'], Path(cli)))
    for command, executable in candidates:
        if executable.is_file():
            flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'DETACHED_PROCESS', 0)
            process_env = os.environ.copy()
            process_env['OLLAMA_HOST'] = urlsplit(config['ollama_url']).netloc
            try:
                subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, creationflags=flags, env=process_env)
                break
            except OSError:
                continue
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        if ollama_ready(config):
            return
        time.sleep(1)
    raise ConnectionError('Ollama недоступна. Откройте приложение Ollama и нажмите «Продолжить».')


def atomic_text(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(text, encoding='utf-8')
    temporary.replace(path)


def atomic_json(path: Path, payload: dict) -> None:
    atomic_text(path, json.dumps(payload, ensure_ascii=False, indent=2))


def source_block(payload: dict) -> str:
    metadata = payload.get('source_metadata') or {}
    if not metadata:
        return ''
    title = str(metadata.get('title') or 'Исходная запись')
    url = str(metadata.get('webpage_url') or '')
    lines = ['## Источник', f'- [{title}](<{url}>)' if url else f'- Файл: {title}']
    labels = (('Автор',metadata.get('author')),('Площадка',metadata.get('site')),
              ('Опубликовано',metadata.get('published')))
    lines.extend(f'- {label}: {value}' for label,value in labels if value)
    duration = metadata.get('duration')
    if isinstance(duration,(int,float)) and duration > 0:
        lines.append(f'- Длительность: {int(duration)//60}:{int(duration)%60:02d}')
    return '\n'.join(lines)+'\n\n'


def installed_models(config: dict) -> set[str]:
    result = request_json(f"{config['ollama_url']}/api/tags", None, 10)
    return {str(model.get("name", "")) for model in result.get("models", [])}


def chat(config: dict, system: str, user: str) -> str:
    payload = {
        "model": config["model"],
        "stream": False,
        "think": False,
        "keep_alive": config.get('keep_alive', 0),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "options": {
            "temperature": config["temperature"],
            "num_ctx": config["num_ctx"],
            "num_predict": config.get('num_predict', 4096),
        },
    }
    result = request_json(
        f"{config['ollama_url']}/api/chat",
        payload,
        int(config["request_timeout_seconds"]),
    )
    content = str(result.get("message", {}).get("content", "")).strip()
    if result.get('done_reason') == 'length':
        raise RuntimeError('Ollama reached its output limit; reduce chunk size or increase num_predict.')
    if not content:
        raise RuntimeError("Ollama returned an empty response")
    return content


def stamp(seconds: float) -> str:
    total = max(0, round(float(seconds)))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def load_transcript(path: Path) -> tuple[dict, list[str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    lines = []
    for segment in payload.get("segments", []):
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        speaker = str(segment.get("speaker", "SPEAKER_UNKNOWN"))
        lines.append(f"[{stamp(segment.get('start', 0))}] {speaker}: {text}")
    if not lines:
        raise ValueError(f"No transcript segments in {path}")
    return payload, lines


def chunks(lines: list[str], limit: int) -> list[str]:
    result: list[str] = []
    current: list[str] = []
    length = 0
    for line in lines:
        if current and length + len(line) + 1 > limit:
            result.append("\n".join(current))
            current = []
            length = 0
        current.append(line)
        length += len(line) + 1
    if current:
        result.append("\n".join(current))
    return result


CHUNK_SYSTEM = """Ты — аккуратный аналитик русскоязычных встреч. Извлекай только то, что действительно сказано. Не додумывай имена, сроки, решения, ссылки или причинно-следственные связи. Сохраняй таймкоды и метки SPEAKER_* как доказательства. Если речь распознана неуверенно или смысл неоднозначен, явно пометь это. Ответ — компактные заметки в Markdown на русском языке."""

CHUNK_PROMPT = """Проанализируй часть {index} из {total} транскрипции. Выдели:
- факты и контекст;
- обсуждавшиеся темы;
- явно принятые решения;
- задачи, ответственных и сроки (только если названы);
- идеи и предложения;
- разногласия и спорные вопросы;
- открытые вопросы и необходимые уточнения;
- упомянутые ссылки, инструменты, документы, места, материалы и другие сущности;
- риски и зависимости.

Для каждого существенного пункта сохрани ближайший таймкод. Не составляй общее резюме всей встречи — это промежуточное извлечение.

ТРАНСКРИПЦИЯ:
{text}"""

CHUNK_SYSTEM += " Риски и зависимости перечисляй только если они прямо названы. Отсутствие срока или бюджета само по себе не доказывает риск, зависимость или причину решения. Не добавляй предположения в скобках. Отсутствие решения о покупке не помещай в раздел принятых решений. Не повторяй один факт в нескольких разделах. Для короткого фрагмента дай короткий ответ."

FINAL_SYSTEM = """Ты — редактор итогов встречи. На входе промежуточные извлечения из последовательных частей одной транскрипции. Объедини их без повторов и без выдумок. Пиши по-русски, ясно и предметно. Сохраняй подтверждающие таймкоды. Не превращай предложения в решения. Не назначай ответственных и сроки, если они не названы. Не исправляй SPEAKER_* на имена без явного основания. Если данных для раздела нет, напиши «Не зафиксировано». Используй визуализации только когда они действительно упрощают понимание и полностью подтверждаются исходными данными."""

FINAL_PROMPT = """Составь итоговый Markdown строго с такой структурой:

# Итоги встречи

## Краткое содержание
Один-два содержательных абзаца.

## Контекст и цель

## Основные темы

## Принятые решения
Нумерованный список. Для каждого: решение, подтверждающий таймкод, при наличии ответственный и срок.

## Задачи и следующие шаги
Markdown-таблица: Задача | Ответственный | Срок | Статус/условие | Источник.

## Идеи и предложения

## Спорные вопросы и разногласия

## Открытые вопросы и уточнения

## Ссылки, инструменты и материалы
Включи названия документов, сервисов, инструментов, мест, снаряжения и материалов. Не создавай URL, если адрес не был произнесён.

## Риски и зависимости

## Участники и роли
Оставляй SPEAKER_*, если имена не установлены достоверно.

## Визуальное представление
Самостоятельно реши, нужна ли здесь визуализация. Если нет — напиши «Не требуется: материал достаточно ясно представлен списками и таблицей выше».
Если нужна, добавь не более двух элементов: Markdown-таблицу для точных сравнений; Mermaid `flowchart` для процесса или зависимостей; Mermaid `timeline` для явно установленной последовательности; Mermaid `pie` только при наличии явно названных сопоставимых чисел.
Не выдумывай числа, проценты, порядок, связи и категории. Не вычисляй доли из неполных данных. Делай диаграмму компактной (до 12 узлов), используй идентификаторы узлов латиницей и заключай русские подписи в кавычки. Проверь, что Mermaid-блок синтаксически замкнут. После каждой визуализации добавь строку «Источник:» с таймкодами.

## Что стоит проверить по исходной записи
Сомнительные распознавания, противоречия и места, требующие ручной проверки.

ПРОМЕЖУТОЧНЫЕ ИЗВЛЕЧЕНИЯ:
{notes}"""

FINAL_SYSTEM += " Сверяй краткое содержание с таблицей задач: ответственный, указанный в таблице, не может одновременно быть неизвестным в резюме. Упоминание человека в третьем лице не устанавливает имя спикера. Не превращай предложение в необходимость или согласованную потребность. В разделе проверки перечисляй только реальные неразборчивые или противоречивые места: повтор таймкода не является ошибкой, явно названное имя само по себе не требует подтверждения. Если дан исходный транскрипт, он имеет приоритет над промежуточными заметками."

def synthesis_prompt(notes, lines, limit):
    prompt = FINAL_PROMPT.format(notes=notes)
    evidence = '\n'.join(lines)
    if len(evidence) <= min(6000, max(0, limit-len(notes))):
        prompt += '\n\nИСХОДНЫЙ ТРАНСКРИПТ ДЛЯ СВЕРКИ ФАКТОВ:\n'+evidence
    return prompt


def summarize(transcript: Path, config: dict, force: bool = False) -> Path:
    output = transcript.parent / "summary.md"
    meta_path = transcript.parent / "summary-meta.json"
    source_hash = hashlib.sha256(transcript.read_bytes()).hexdigest()
    pipeline = hashlib.sha256(json.dumps([CHUNK_SYSTEM,CHUNK_PROMPT,FINAL_SYSTEM,FINAL_PROMPT,
        config.get('num_ctx'),config.get('chunk_characters'),config.get('synthesis_characters'),
        config.get('temperature'),config.get('num_predict')],ensure_ascii=False).encode()).hexdigest()
    if output.exists() and meta_path.exists() and not force:
        try:
            previous = json.loads(meta_path.read_text(encoding="utf-8"))
            if previous.get("source_sha256") == source_hash and previous.get("model") == config["model"] and previous.get("summary_schema_version") == config["summary_schema_version"] and previous.get('pipeline') == pipeline:
                print(f"Summary already current: {output}")
                return output
        except Exception:
            pass

    payload, lines = load_transcript(transcript)
    parts = chunks(lines, int(config["chunk_characters"]))
    checkpoint_dir = transcript.parent / 'summary-checkpoints'
    checkpoint_dir.mkdir(exist_ok=True)
    notes = []
    for index, part in enumerate(parts, 1):
        key = hashlib.sha256(json.dumps({
            'source': source_hash, 'model': config['model'], 'pipeline': pipeline,
            'schema': config['summary_schema_version'], 'part': part,
            'index': index, 'total': len(parts),
        }, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()[:20]
        checkpoint = checkpoint_dir / f'chunk-{index:03d}-{key}.json'
        note = None
        if checkpoint.exists() and not force:
            try:
                cached = json.loads(checkpoint.read_text(encoding='utf-8'))
                note = cached.get('note') if cached.get('key') == key else None
            except (OSError, ValueError, TypeError):
                pass
        if note:
            print(f"Checkpoint: chunk {index}/{len(parts)} already analyzed")
        else:
            print(f"Analyzing chunk {index}/{len(parts)}: {transcript.parent.name}")
            note = chat(config, CHUNK_SYSTEM, CHUNK_PROMPT.format(index=index, total=len(parts), text=part))
            atomic_json(checkpoint, {'key': key, 'index': index, 'total': len(parts), 'note': note})
        notes.append(note)

    joined_notes = "\n\n---\n\n".join(notes)
    # Bound final synthesis too. Long meetings previously silently overflowed
    # the model context, even though the input transcript was split correctly.
    limit = int(config.get('synthesis_characters', 18000))
    for level in range(8):
        if len(joined_notes) <= limit:
            break
        groups = [joined_notes[i:i+limit] for i in range(0,len(joined_notes),limit)]
        reduced = []
        for index, group in enumerate(groups):
            key = hashlib.sha256(json.dumps([config['model'],config['summary_schema_version'],pipeline,level,group],ensure_ascii=False).encode()).hexdigest()[:20]
            checkpoint = checkpoint_dir/f'reduce-{key}.json'
            if checkpoint.exists() and not force:
                text = json.loads(checkpoint.read_text(encoding='utf-8'))['note']
            else:
                print(f'Summary context reduction {level+1}, {index+1}/{len(groups)}')
                text = chat(config, CHUNK_SYSTEM, 'Сожми заметки минимум вдвое. Сохрани решения, задачи, имена, числа, разногласия и таймкоды. Не добавляй выводы. ЗАМЕТКИ:\n'+group)
                atomic_json(checkpoint, {'note': text})
            reduced.append(text)
        smaller = '\n\n'.join(reduced)
        if len(smaller) >= len(joined_notes):
            raise RuntimeError('LLM не смогла сжать заметки до контекста. Части сохранены; увеличьте synthesis_characters или повторите.')
        joined_notes = smaller
    if len(joined_notes) > limit:
        raise RuntimeError('Summary exceeds synthesis context budget; chunk notes are saved.')
    final_key = hashlib.sha256(json.dumps({
        'source': source_hash, 'model': config['model'], 'pipeline': pipeline,
        'schema': config['summary_schema_version'], 'notes': joined_notes,
    }, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()[:20]
    final_checkpoint = checkpoint_dir / f'final-{final_key}.json'
    final = None
    if final_checkpoint.exists() and not force:
        try:
            cached = json.loads(final_checkpoint.read_text(encoding='utf-8'))
            final = cached.get('summary') if cached.get('key') == final_key else None
        except (OSError, ValueError, TypeError):
            pass
    if final:
        print('Checkpoint: final synthesis already complete')
    else:
        print(f"Synthesizing summary: {transcript.parent.name}")
        final = chat(config, FINAL_SYSTEM, synthesis_prompt(joined_notes,lines,limit))
        atomic_json(final_checkpoint, {'key': final_key, 'summary': final})
    header = (
        f"<!-- Generated locally with {config['model']} at {datetime.now().astimezone().isoformat()} -->\n"
        f"<!-- Source: {transcript.name}; language: {payload.get('language', 'unknown')} -->\n\n"
    )
    atomic_text(output, header + source_block(payload) + final.rstrip() + "\n")
    atomic_json(meta_path, {
                "source": str(transcript),
                "source_sha256": source_hash,
                "pipeline": pipeline,
                "model": config["model"],
                "summary_schema_version": config["summary_schema_version"],
                "chunks": len(parts),
                "created_at": datetime.now().astimezone().isoformat(),
            })
    print(f"Done: {output}")
    return output


def candidates() -> list[Path]:
    return sorted(WHISPERX_ROOT.glob("*/transcript.json"), key=lambda path: path.stat().st_mtime)


def run_pending(config: dict, force: bool = False) -> None:
    ensure_ollama(config)
    names = installed_models(config)
    if config["model"] not in names and f"{config['model']}:latest" not in names:
        raise RuntimeError(f"Model {config['model']} is not installed")
    for transcript in candidates():
        summarize(transcript, config, force=force)


def main() -> int:
    parser = argparse.ArgumentParser(description="Local meeting summary generator using Ollama")
    parser.add_argument("transcripts", nargs="*", type=Path)
    parser.add_argument("--all", action="store_true", help="Process all WhisperX transcripts")
    parser.add_argument("--watch", action="store_true", help="Watch for new WhisperX transcripts")
    parser.add_argument("--force", action="store_true", help="Regenerate existing summaries")
    parser.add_argument('--model', help='Use an installed local Ollama model for this run')
    args = parser.parse_args()
    if args.watch and (ROOT / 'voice_desk.py').exists():
        print('Automatic summaries are now controlled by your choice in Voice Desk.')
        return 0
    config = load_config()
    if args.model:
        config['model'] = args.model

    if args.watch and not acquire_mutex():
        print("Summary watcher is already running.")
        return 0

    for transcript in args.transcripts:
        summarize(transcript.resolve(), config, force=args.force)
    if args.all:
        run_pending(config, force=args.force)
    if args.watch:
        print(f"Watching {WHISPERX_ROOT} for summaries using {config['model']}.")
        while True:
            try:
                run_pending(config, force=False)
            except (ConnectionError, RuntimeError, urllib.error.URLError) as exc:
                print(f"Waiting: {exc}", file=sys.stderr)
            time.sleep(int(config["poll_seconds"]))
    if not args.transcripts and not args.all and not args.watch:
        parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
