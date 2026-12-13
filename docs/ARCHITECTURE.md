# Architecture

Model profiles (2026-12-10): the two Textual modes select processing stages, while `asr-config.json` selects ASR independently. `fast` can run GigaAM CTC; `whisperx` can run GigaAM RNN-T followed by pyannote without repeating ASR or forced alignment. `asr_runner.py` runs in its own CPU environment. Silero segments retain original offsets and have atomic per-chunk checkpoints. A `processing-recipe.json` snapshot freezes the selected ASR and summary configuration for resume. See [model profiles](MODEL-PROFILES.md).

Summary synthesis now bounds the intermediate notes as well as input chunks. Oversized notes are reduced through checkpointed levels. Output cut off by a generation limit is treated as incomplete rather than saved as a finished summary.

```text
local media ────────────────────────→ incoming/ → stable-file scanner ─┐
URL → yt-dlp durable import → audio → incoming/ ──────────────────────┤
                                                                      ↓
                                          SQLite durable queue → background worker
                                                                 ├─ Faster-Whisper
                                                                 └─ WhisperX → optional Ollama summary
                                Textual TUI ← status/progress ────────┘
```

The scanner waits until size and modification time are stable before registering a file. It reconciles deleted and replaced files: stale entries move to history and cannot be launched. Choices remain drafts until **Start queue** is pressed. Heavy jobs run sequentially.

Single-URL imports live in their own SQLite table. `media_import.py` probes metadata, rejects playlists, downloads only the best available audio, and atomically moves the completed file into `incoming/url-imports`. Partial yt-dlp downloads remain under `state/url-imports` and continue after a restart. The resulting queue job retains the original URL, title, author, site, publication date, and duration.

SQLite (`state/desk.sqlite3`) separates UI lifetime from processing lifetime. Closing the TUI does not stop the worker. Named Windows mutexes prevent duplicate services, UIs, and engines. Jobs interrupted by a reboot keep their recipe and are marked for explicit resume rather than silently duplicated.

WhisperX writes atomic stage checkpoints after transcription and alignment, followed by the complete diarized transcript. Summary generation checkpoints every analyzed chunk and the final synthesis. A resume repeats at most the in-flight model call; completed stages are reused only when the audio fingerprint, engine, model, and speaker settings still match.

Video containers first become a 16 kHz mono FLAC checkpoint under `state/media-cache`. This avoids decoding the video again after a reboot and keeps both ML engines on the same audio-only path.

Faster-Whisper and WhisperX use separate virtual environments because their binary dependencies differ. Textual uses a third lightweight environment. Ollama is reached only on its local HTTP API. Hugging Face credentials are read from the user's local credential store and are not copied into outputs.

Progress is only determinate where the engine exposes audio position. WhisperX stage progress and Ollama generation are intentionally indeterminate rather than fabricated percentages.

Result directories use the sanitized source stem plus the durable SQLite job ID (`Meeting name [42]`). The ID prevents collisions without hiding the human-readable recording name.
