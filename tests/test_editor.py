import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "desktop/tests/fixtures/demo_api.py"


class DemoTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def call(self, method, **params):
        payload = {"id": 7, "method": method, "params": params}
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", SCRIPT, self.root],
            input=json.dumps(payload) + "\n", capture_output=True,
            encoding="utf-8", check=True, timeout=10,
        )
        reply = json.loads(result.stdout)
        self.assertEqual(reply["id"], 7)
        return reply

    def test_roundtrip(self):
        doc = self.call("open")["result"]
        self.assertEqual([s["startMs"] for s in doc["segments"]], [0, 2000, 4000])
        path = self.root / "demo-v1/whisperx-transcripts/Диалог/transcript.json"
        self.assertEqual(Path(json.loads(path.read_bytes())["source"]).read_bytes()[:4], b"RIFF")
        edit = dict(id=doc["id"], revision=0, texts=["Раз\nдва", "Ми", "Ля"])
        self.assertEqual(self.call("save", **edit)["result"]["revision"], 1)
        self.assertEqual(self.call("save", **edit)["error"], "conflict")
        self.assertEqual(self.call("open")["result"]["segments"][0]["text"], "Раз\nдва")
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), doc["id"])
        path.write_bytes(path.read_bytes() + b"\n")
        edit["revision"] = 1
        self.assertEqual(self.call("save", **edit)["error"], "conflict")
        self.assertEqual(self.call("open")["result"]["revision"], 0)

    def test_reject_invalid(self):
        self.assertEqual(self.call("hello", version=1)["result"], {"version": 1})
        self.assertEqual(self.call("hello", version=2)["error"], "incompatible")
        doc = self.call("open")["result"]
        self.assertEqual(self.call("save", id=doc["id"], revision=0, texts=[])["error"], "invalid")
        self.assertEqual(self.call("open")["result"]["revision"], 0)


if __name__ == "__main__":
    unittest.main()
