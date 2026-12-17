"""Local JSON Lines bridge. The first client opens one synthetic transcript."""

import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


class EditorError(Exception):
    pass


class Document:
    def __init__(self, root: Path):
        self.path = root / "whisperx-transcripts" / "Диалог" / "transcript.json"
        self.database = root / "state" / "editor.sqlite3"

    def request(self, method, params):
        if method == "hello":
            if params.get("version") != 1:
                raise EditorError("incompatible")
            return {"version": 1}
        if method not in ("open", "save"):
            raise EditorError("invalid")

        raw = self.path.read_bytes()
        key = hashlib.sha256(raw).hexdigest()
        source = json.loads(raw.decode("utf-8-sig"))
        rows = source["segments"]
        segments = [
            {"id": str(i), "startMs": round(row["start"] * 1000),
             "endMs": round(row["end"] * 1000), "text": row["text"],
             "speaker": row.get("speaker")}
            for i, row in enumerate(rows)
        ]
        if not segments or any(not isinstance(s["text"], str) or
                               not 0 <= s["startMs"] < s["endMs"] for s in segments):
            raise EditorError("invalidSource")

        with closing(sqlite3.connect(self.database, timeout=2)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS demo_edits (
                source_hash TEXT PRIMARY KEY, revision INTEGER NOT NULL, texts TEXT NOT NULL
            )""")
            if method == "save":
                db.execute("BEGIN IMMEDIATE")
            saved = db.execute(
                "SELECT revision, texts FROM demo_edits WHERE source_hash=?", (key,)
            ).fetchone()
            revision = saved[0] if saved else 0
            if method == "open":
                if saved:
                    for segment, text in zip(segments, json.loads(saved[1]), strict=True):
                        segment["text"] = text
                return {"id": key, "revision": revision, "segments": segments,
                        "title": Path(source["source"]).stem}

            if params.get("id") != key or params.get("revision") != revision:
                raise EditorError("conflict")
            texts = params.get("texts")
            if (not isinstance(texts, list) or len(texts) != len(segments)
                    or any(not isinstance(t, str) or len(t) > 10000 for t in texts)):
                raise EditorError("invalid")
            db.execute("INSERT OR REPLACE INTO demo_edits VALUES (?, ?, ?)",
                       (key, revision + 1, json.dumps(texts, ensure_ascii=False)))
            return {"revision": revision + 1}


def serve_document(document):
    for line in sys.stdin:
        reply = {"id": None}
        try:
            request = json.loads(line)
            reply["id"] = request["id"]
            reply["result"] = document.request(request["method"], request.get("params", {}))
        except EditorError as error:
            reply["error"] = str(error)
        except sqlite3.Error:
            reply["error"] = "database"
        except (OSError, KeyError, TypeError, ValueError, AttributeError, OverflowError):
            reply["error"] = "invalidSource"
        print(json.dumps(reply, ensure_ascii=False), flush=True)


def serve(root: Path):
    serve_document(Document(root))
