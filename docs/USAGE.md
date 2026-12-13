# Usage

1. Copy or synchronize supported audio/video into `incoming`, or press `U` to enter one public video URL.
2. Wait for the Voice Desk window; open `Open-VoiceDesk.cmd` if it is closed.
3. Select a row with arrows or the mouse. Press `1` for regular transcription or `2` for WhisperX.
4. For WhisperX, choose the speaker count and whether to create a summary.
5. Reorder selected jobs with `Ctrl+Up` / `Ctrl+Down`, then press `Ctrl+Enter`.

Keys: arrows select; `U` imports one URL; `1`/`2` choose mode; Space defers; `R` resumes a failed or interrupted job with its saved settings; `M` deliberately changes its mode; `H` toggles history; `O` opens output; `L` opens the job log; `I` opens incoming; `Q` closes only the panel.

Supported audio: AAC, FLAC, M4A, MP3, OGG, OPUS, WAV, and WMA. Supported video: AVI, M4V, MKV, MOV, MP4, MTS, TS, and WEBM, subject to FFmpeg decoder support. For a very large manual copy, copy outside `incoming` first and move the complete file into it.

URL imports request the best separate audio stream and fall back to the source media only when a site exposes no audio-only stream. A URL that is already queued is not duplicated; entering a failed URL again retries it. Playlists, local/private network addresses, embedded credentials, and DRM sources are rejected. If a site requires login, set `cookies_from_browser` to `chrome`, `edge`, `firefox`, or another supported browser in `media-config.json`; leave it empty otherwise. Browser cookies are credentials—never commit or export them.
