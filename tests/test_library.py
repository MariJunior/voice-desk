import tempfile
import json
import unittest
from pathlib import Path
from editor.library import Library
from editor.api import EditorError


class LibraryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "state").mkdir()
        (self.root / "incoming").mkdir()
        self.lib = Library(self.root)
        self.path = self.root / "transcripts/legacy/transcript.json"
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps(dict(metadata=dict(source="D:/old/test.wav"),
            segments=[dict(start=0, end=2, text="hello")])))

    def test_versions(self):
        card = self.lib.scan()["items"][0]
        self.assertFalse(card["audio"])
        edit = dict(id=card["id"], revision=0, texts=["Привет"])
        self.lib.request("save", edit)
        with self.assertRaises(EditorError):
            self.lib.request("save", edit)
        self.path.write_bytes(self.path.read_bytes()+b" ")
        self.assertEqual(len(self.lib.scan()["items"]), 2)
        old = self.lib.scan(card["id"])
        self.assertTrue(old["archived"])
        self.assertEqual(old["segments"][0]["text"], "Привет")

    def test_no_silent_relink(self):
        audio = self.root / "incoming/test.wav"
        audio.write_bytes(b"wav")
        card = self.lib.scan()["items"][0]
        self.assertTrue(card["candidate"])
        self.assertFalse(card["audio"])
        self.lib.request("link", dict(id=card["id"], path=str(audio)))
        self.assertEqual(Library(self.root).scan(card["id"])["mediaPath"], str(audio.resolve()))

    def test_partial_and_corrupt(self):
        self.path.write_text('{"checkpoint_kind":"aligned"}')
        self.assertFalse(self.lib.scan()["items"])
        self.path.write_text('bad')
        self.assertEqual(self.lib.scan()["errors"], 1)


if __name__ == "__main__":
    unittest.main()
