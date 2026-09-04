# Voice Desk

Local, privacy-first pipeline for long voice notes and meetings:

`phone / file → Syncthing inbox → interactive queue → transcript → optional speaker labels → optional structured summary`

Voice Desk keeps audio and generated text on your computer. A Textual terminal UI lets you select only the recordings you want, choose a processing mode, reorder a batch, and monitor honest stage-based progress.

![Voice Desk demo](docs/voice-desk.svg)

## What it combines

- **Faster-Whisper** — regular transcription, currently using `medium` with CPU/INT8 defaults.
- **WhisperX + pyannote** — word alignment and speaker diarization. Set speakers to `1` for a monologue, `0` for automatic detection, or provide an exact count.
- **Ollama + Qwen 3.5 4B** — optional local `summary.md`: context, topics, decisions, tasks, ideas, disagreements, open questions, links/tools/materials, risks, and uncertain passages.
- **Textual** — mouse and keyboard-friendly queue interface.
- **Syncthing** — optional phone-to-PC delivery. Voice Desk also accepts manual file copies.

## Important status

This is a Windows-first, CPU-tested personal project extracted from a working installation. The repository is an early portable release: review the installer and try it with a short non-sensitive recording before relying on it. Existing environments are never modified by the installer unless you deliberately choose the same directory.

## Quick start

Prerequisites: Windows 10/11, Python 3.11, `uv`, FFmpeg, Ollama, and enough free disk space. WhisperX diarization also needs a Hugging Face account, access to the pyannote model, and a local `hf auth login`.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\Install.ps1 -InstallDir "$env:LOCALAPPDATA\VoiceDesk"
```

Then run `Open-VoiceDesk.cmd` in the selected install directory. See [Windows installation](docs/INSTALL-WINDOWS.md), [phone sync](docs/PHONE-SYNC.md), and [usage](docs/USAGE.md).

## Output

Regular mode creates `transcript.md`, `transcript.txt`, and `transcript.json`. WhisperX adds word timestamps and `SPEAKER_00` labels. When explicitly selected, Ollama creates `summary.md` beside the WhisperX transcript.

No recording-length limit is imposed by Voice Desk. Practical limits are disk space, RAM, model context, decoder support, and processing time.

## Privacy

Never commit recordings, transcripts, summaries, models, logs, queue databases, `.env` files, tokens, or Syncthing identity/configuration. The included `.gitignore` blocks common forms of these files. Always review `git status` before publishing.

## Limitations

- CPU transcription and especially WhisperX diarization can be slower than real time.
- Speaker labels may split or merge people incorrectly.
- Names, specialist terminology, and noisy speech may be mistranscribed.
- A summary inherits transcription errors and can still contain LLM mistakes; verify important claims against the audio.
- Windows sleep stops synchronization and processing until wake. Syncthing can relay between different networks while both devices are awake and online.

See [architecture](docs/ARCHITECTURE.md), [security](SECURITY.md), and [contributing](CONTRIBUTING.md).
