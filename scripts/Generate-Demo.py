"""Generate the documentation screenshot with synthetic queue data."""
import asyncio
import os
import tempfile
import time
from pathlib import Path

temporary = tempfile.TemporaryDirectory(prefix="voice-desk-demo-")
os.environ["VOICE_DESK_ROOT"] = temporary.name

import desk_core
from voice_desk import VoiceDesk

now = time.time()
incoming = Path(temporary.name) / "incoming"
incoming.mkdir()
with desk_core.connect() as database:
    database.execute(
        "INSERT INTO jobs(fingerprint,source,status,engine,summary,stage,created,updated,position) "
        "VALUES ('demo-a',?,'draft','whisperx',1,'Selected — press Start queue',?,?,1)",
        (str(incoming / "design-review.m4a"), now, now),
    )
    database.execute(
        "INSERT INTO jobs(fingerprint,source,status,stage,created,updated) "
        "VALUES ('demo-b',?,'waiting','Choose a mode',?,?)",
        (str(incoming / "voice-note.m4a"), now, now),
    )

async def main():
    application = VoiceDesk()
    async with application.run_test(size=(120, 38)) as pilot:
        await pilot.pause()
        application.save_screenshot(str(Path(__file__).resolve().parents[1] / "docs" / "voice-desk.svg"))

asyncio.run(main())
