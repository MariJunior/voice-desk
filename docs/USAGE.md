# Usage

1. Copy or synchronize supported audio into `incoming`.
2. Wait for the Voice Desk window; open `Open-VoiceDesk.cmd` if it is closed.
3. Select a row with arrows or the mouse. Press `1` for regular transcription or `2` for WhisperX.
4. For WhisperX, choose the speaker count and whether to create a summary.
5. Reorder selected jobs with `Ctrl+Up` / `Ctrl+Down`, then press `Ctrl+Enter`.

Keys: arrows select; `1`/`2` choose mode; Space defers; `H` toggles history; `O` opens output; `L` opens the job log; `I` opens incoming; `Q` closes only the panel.

Supported containers: AAC, FLAC, M4A, MP3, MP4, OGG, OPUS, WAV, WEBM, and WMA, subject to FFmpeg decoder support. For a very large manual copy, copy outside `incoming` first and move the complete file into it.
