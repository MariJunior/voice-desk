"""Bootstrap only the demo workspace. Never initialize the real Voice Desk service."""

import sys
import tempfile
from pathlib import Path

from create_workspace import populate

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src" / "voice_desk"))
from editor.api import serve


def ensure_demo(profile: Path) -> Path:
    root = profile / "demo-v1"
    if not root.exists():
        with tempfile.TemporaryDirectory(dir=profile) as temp:
            staging = Path(temp) / root.name
            staging.mkdir()
            populate(staging, root)
            staging.rename(root)
    return root


if __name__ == "__main__":
    serve(ensure_demo(Path(sys.argv[1])))

