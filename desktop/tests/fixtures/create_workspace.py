"""Create isolated synthetic Voice Desk data using only the standard library."""

import json
import math
import struct
import tempfile
import wave
from pathlib import Path

RATE = 16000
NOTES = [(440, "Первая нота — ля."), (660, "Вторая нота — ми."), (880, "Последняя нота — ля.")]


def create_workspace() -> Path:
    root = Path(tempfile.mkdtemp(prefix="voice-desk-demo-"))
    populate(root)
    return root


def populate(root: Path, destination: Path | None = None) -> None:
    (root / "incoming").mkdir()
    (root / "state").mkdir()
    source = root / "incoming" / "Три ноты.wav"
    segments = []
    with wave.open(str(source), "wb") as audio:
        audio.setparams((1, 2, RATE, 0, "NONE", ""))
        for index, (frequency, label) in enumerate(NOTES):
            start = 2 * index
            segments.append({"start": start, "end": start + 1.5, "text": label})
            samples = bytearray()
            for i in range(3 * RATE // 2):
                gain = min(1, i / 160, (3 * RATE // 2 - i) / 160)
                sample = 3500 * gain * math.sin(math.tau * frequency * i / RATE)
                samples.extend(struct.pack("<h", round(sample)))
            audio.writeframesraw(samples)
            audio.writeframesraw(bytes(RATE))  # half a second of silence

    def save(name: str, data: dict):
        folder = root / name
        folder.mkdir(parents=True)
        (folder / "transcript.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    save("transcripts/Обычная запись", {
        "metadata": {"source": str((destination or root) / "incoming" / source.name), "language": "ru", "audio_duration_seconds": 6},
        "segments": segments,
    })
    save("whisperx-transcripts/Диалог", {
        "source": str((destination or root) / "incoming" / source.name),
        "model": "demo",
        "language": "ru",
        "checkpoint_kind": "complete",
        "segments": [
            {**segment, "speaker": f"SPEAKER_{i % 2:02d}"}
            for i, segment in enumerate(segments)
        ],
    })
    save("whisperx-transcripts/Нет аудио", {
        "source": str((destination or root) / "incoming" / "missing.wav"),
        "segments": segments,
    })


if __name__ == "__main__":
    print(create_workspace())
