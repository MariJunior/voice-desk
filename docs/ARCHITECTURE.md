# Architecture

```text
incoming/ → stable-file scanner → SQLite durable queue → background worker
                                                     ├─ Faster-Whisper
                                                     └─ WhisperX → optional Ollama summary
                    Textual TUI ← status/progress ───┘
```

The scanner waits until size and modification time are stable before registering a file. It reconciles deleted and replaced files: stale entries move to history and cannot be launched. Choices remain drafts until **Start queue** is pressed. Heavy jobs run sequentially.

SQLite (`state/desk.sqlite3`) separates UI lifetime from processing lifetime. Closing the TUI does not stop the worker. Named Windows mutexes prevent duplicate services, UIs, and engines. Jobs interrupted by a reboot are marked for explicit retry rather than silently duplicated.

Faster-Whisper and WhisperX use separate virtual environments because their binary dependencies differ. Textual uses a third lightweight environment. Ollama is reached only on its local HTTP API. Hugging Face credentials are read from the user's local credential store and are not copied into outputs.

Progress is only determinate where the engine exposes audio position. WhisperX stage progress and Ollama generation are intentionally indeterminate rather than fabricated percentages.
