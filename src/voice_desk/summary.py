from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
WHISPERX_ROOT = ROOT / "whisperx-transcripts"
CONFIG = ROOT / "summary-config.json"
DEFAULT_CONFIG = {
    "model": "qwen3.5:4b",
    "ollama_url": "http://127.0.0.1:11434",
    "chunk_characters": 18000,
    "poll_seconds": 30,
    "request_timeout_seconds": 1800,
    "num_ctx": 32768,
    "temperature": 0.2,
    "summary_schema_version": 2,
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


def installed_models(config: dict) -> set[str]:
    result = request_json(f"{config['ollama_url']}/api/tags", None, 10)
    return {str(model.get("name", "")) for model in result.get("models", [])}


def chat(config: dict, system: str, user: str) -> str:
    payload = {
        "model": config["model"],
        "stream": False,
        "think": False,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "options": {
            "temperature": config["temperature"],
            "num_ctx": config["num_ctx"],
        },
    }
    result = request_json(
        f"{config['ollama_url']}/api/chat",
        payload,
        int(config["request_timeout_seconds"]),
    )
    content = str(result.get("message", {}).get("content", "")).strip()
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


def summarize(transcript: Path, config: dict, force: bool = False) -> Path:
    output = transcript.parent / "summary.md"
    meta_path = transcript.parent / "summary-meta.json"
    source_hash = hashlib.sha256(transcript.read_bytes()).hexdigest()
    if output.exists() and meta_path.exists() and not force:
        try:
            previous = json.loads(meta_path.read_text(encoding="utf-8"))
            if previous.get("source_sha256") == source_hash and previous.get("model") == config["model"] and previous.get("summary_schema_version") == config["summary_schema_version"]:
                print(f"Summary already current: {output}")
                return output
        except Exception:
            pass

    payload, lines = load_transcript(transcript)
    parts = chunks(lines, int(config["chunk_characters"]))
    notes = []
    for index, part in enumerate(parts, 1):
        print(f"Analyzing chunk {index}/{len(parts)}: {transcript.parent.name}")
        notes.append(chat(config, CHUNK_SYSTEM, CHUNK_PROMPT.format(index=index, total=len(parts), text=part)))

    print(f"Synthesizing summary: {transcript.parent.name}")
    final = chat(config, FINAL_SYSTEM, FINAL_PROMPT.format(notes="\n\n---\n\n".join(notes)))
    header = (
        f"<!-- Generated locally with {config['model']} at {datetime.now().astimezone().isoformat()} -->\n"
        f"<!-- Source: {transcript.name}; language: {payload.get('language', 'unknown')} -->\n\n"
    )
    temporary = output.with_suffix(".md.tmp")
    temporary.write_text(header + final.rstrip() + "\n", encoding="utf-8")
    temporary.replace(output)
    meta_path.write_text(
        json.dumps(
            {
                "source": str(transcript),
                "source_sha256": source_hash,
                "model": config["model"],
                "summary_schema_version": config["summary_schema_version"],
                "chunks": len(parts),
                "created_at": datetime.now().astimezone().isoformat(),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Done: {output}")
    return output


def candidates() -> list[Path]:
    return sorted(WHISPERX_ROOT.glob("*/transcript.json"), key=lambda path: path.stat().st_mtime)


def run_pending(config: dict, force: bool = False) -> None:
    if not ollama_ready(config):
        raise ConnectionError("Ollama is not available at http://127.0.0.1:11434")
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
    args = parser.parse_args()
    if args.watch and (ROOT / 'voice_desk.py').exists():
        print('Automatic summaries are now controlled by your choice in Voice Desk.')
        return 0
    config = load_config()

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
