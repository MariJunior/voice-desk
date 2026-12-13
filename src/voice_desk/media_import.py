"""Durable single-URL importer. Runs outside the Textual process."""
from __future__ import annotations

import json
import re
import shutil
import sys
import time
import traceback
from pathlib import Path

from desk_core import ROOT, Mutex, connect, register_source, setting, update_url_import
from desk_engine import configure_ffmpeg


def clean_name(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', value).strip(' .')
    value = re.sub(r'\s+', ' ', value) or 'Видео'
    return value[:140].rstrip()


def friendly_error(exc: Exception) -> str:
    text = str(exc)
    lowered = text.lower()
    if 'unsupported url' in lowered:
        return 'Сайт или эта ссылка пока не поддерживаются yt-dlp.'
    if 'private video' in lowered or 'sign in' in lowered or 'login' in lowered or 'cookies' in lowered:
        return 'Видео требует входа. При необходимости настройте cookies_from_browser в media-config.json.'
    if 'requested format is not available' in lowered:
        return 'У видео не найдена доступная аудиодорожка.'
    if 'http error 403' in lowered or 'forbidden' in lowered:
        return 'Сайт отклонил загрузку (403). Обновите yt-dlp или используйте авторизацию браузера.'
    return text[-1000:] or type(exc).__name__


def load_media_config() -> dict:
    path = ROOT / 'media-config.json'
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding='utf-8-sig'))


def ydl_options(temp: Path, hook=None) -> dict:
    app_config = json.loads((ROOT / 'config.json').read_text(encoding='utf-8-sig'))
    ffmpeg = configure_ffmpeg(app_config)
    config = load_media_config()
    options = {
        'format': 'bestaudio/best',
        'noplaylist': True,
        'continuedl': True,
        'overwrites': False,
        'retries': 10,
        'fragment_retries': 10,
        'socket_timeout': 30,
        'quiet': True,
        'no_warnings': True,
        'noprogress': True,
        'ffmpeg_location': str(ffmpeg.parent),
        'paths': {'home': str(temp)},
        'outtmpl': {'default': 'source.%(ext)s'},
    }
    browser = str(config.get('cookies_from_browser') or '').strip().lower()
    if browser:
        if browser not in {'brave','chrome','chromium','edge','firefox','opera','safari','vivaldi','whale'}:
            raise ValueError('Неизвестный браузер в media-config.json: cookies_from_browser')
        options['cookiesfrombrowser'] = (browser, None, None, None)
    if hook:
        options['progress_hooks'] = [hook]
    return options


def metadata_from(info: dict, url: str) -> dict:
    upload_date = str(info.get('upload_date') or '')
    if len(upload_date) == 8 and upload_date.isdigit():
        upload_date = f'{upload_date[:4]}-{upload_date[4:6]}-{upload_date[6:]}'
    return {
        'source_kind': 'url',
        'title': str(info.get('title') or 'Видео'),
        'webpage_url': str(info.get('webpage_url') or info.get('original_url') or url),
        'original_url': url,
        'site': str(info.get('extractor_key') or info.get('extractor') or ''),
        'author': str(info.get('uploader') or info.get('channel') or info.get('creator') or ''),
        'published': upload_date,
        'duration': info.get('duration'),
        'media_id': str(info.get('id') or ''),
    }


def run(import_id: int) -> None:
    lock = Mutex('VoiceDeskMediaImporter')
    if not lock.acquired:
        raise RuntimeError('Другой URL уже загружается')
    with connect() as db:
        row = db.execute("SELECT * FROM url_imports WHERE id=? AND status='queued'", (import_id,)).fetchone()
        if not row:
            return
        url = row['url']
    temp = ROOT / 'state' / 'url-imports' / str(import_id)
    temp.mkdir(parents=True, exist_ok=True)
    last_update = 0.0

    def progress(data: dict) -> None:
        nonlocal last_update
        now = time.monotonic()
        if now - last_update < 0.5 and data.get('status') != 'finished':
            return
        last_update = now
        info = data.get('info_dict') or {}
        title = str(info.get('title') or '')
        total = data.get('total_bytes') or data.get('total_bytes_estimate') or 0
        downloaded = data.get('downloaded_bytes') or 0
        percent = min(100.0, downloaded / total * 100) if total else None
        speed = data.get('speed') or 0
        detail = f'{downloaded / 1048576:.1f} МиБ'
        if total:
            detail += f' / {total / 1048576:.1f} МиБ'
        if speed:
            detail += f' • {speed / 1048576:.1f} МиБ/с'
        update_url_import(import_id, status='downloading', title=title, progress=percent,
                          stage='Аудиодорожка загружена' if data.get('status') == 'finished' else f'Скачивание • {detail}')

    try:
        from yt_dlp import YoutubeDL
        update_url_import(import_id, status='probing', stage='Проверка ссылки и метаданных', error='')
        with YoutubeDL(ydl_options(temp)) as ydl:
            probe = ydl.extract_info(url, download=False)
        if not probe or probe.get('_type') in ('playlist','multi_video') or probe.get('entries') is not None:
            raise ValueError('Плейлисты и многосерийные страницы не поддерживаются. Укажите ссылку на одно видео.')
        meta = metadata_from(probe, url)
        update_url_import(import_id, title=meta['title'], site=meta['site'], author=meta['author'],
                          published=meta['published'], duration=meta['duration'], stage='Начинаю загрузку аудиодорожки')
        with YoutubeDL(ydl_options(temp, progress)) as ydl:
            info = ydl.extract_info(url, download=True)
        meta = metadata_from(info or probe, url)
        candidates = [path for path in temp.glob('source.*') if path.is_file() and path.suffix not in ('.part','.ytdl')]
        if not candidates:
            raise FileNotFoundError('yt-dlp завершился, но загруженный медиафайл не найден')
        downloaded = max(candidates, key=lambda path: path.stat().st_size)
        destination_dir = ROOT / 'incoming' / 'url-imports'
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination = destination_dir / f"{clean_name(meta['title'])} [URL-{import_id}]{downloaded.suffix.lower()}"
        if destination.exists():
            downloaded.unlink()
        else:
            shutil.move(str(downloaded), destination)
        job_id, _ = register_source(destination, meta)
        update_url_import(import_id, status='done', progress=100, downloaded=str(destination),
                          title=meta['title'], site=meta['site'], author=meta['author'], published=meta['published'],
                          duration=meta['duration'], stage=f'Добавлено в очередь • задача {job_id}', error='')
        setting('attention', time.time())
    except Exception as exc:
        update_url_import(import_id, status='error', progress=None, stage='Не удалось импортировать ссылку', error=friendly_error(exc))
        setting('attention', time.time())
        traceback.print_exc()


if __name__ == '__main__':
    run(int(sys.argv[1]))
