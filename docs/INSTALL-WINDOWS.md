# Windows installation

## Prerequisites

- Python 3.11 available to `uv`
- `uv` package manager
- FFmpeg on `PATH`
- Ollama with `qwen3.5:4b` for summaries
- Hugging Face CLI login and accepted pyannote access for diarization

Run the installer from PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\Install.ps1
```

It creates three isolated environments inside the install directory. It does not edit an existing Voice Desk installation unless the same `-InstallDir` is explicitly supplied. Review generated `config.json` and `summary-config.json`, then open `Open-VoiceDesk.cmd`.

For automatic startup, create a user Startup-folder shortcut to `Open-VoiceDesk.cmd`. This starts after interactive Windows sign-in, not while the computer is asleep or before login.

The initial model downloads can require several gigabytes. WhisperX/PyTorch packaging varies by hardware; the installer currently targets the CPU-tested path. GPU acceleration requires platform-specific validation and is intentionally not enabled automatically.
