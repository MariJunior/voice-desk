import asyncio
import os
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

TEST_ROOT=tempfile.TemporaryDirectory(prefix='voice-desk-test-')
os.environ['VOICE_DESK_ROOT']=TEST_ROOT.name
import desk_core as core
from voice_desk import VoiceDesk, Options

class QueueTests(unittest.TestCase):
    def test_flow(self):
        source=core.ROOT/'incoming'/'test.wav'
        source.parent.mkdir(exist_ok=True)
        source.write_bytes(b'RIFF-test')
        scanner=core.Scanner(stable_seconds=0)
        self.assertEqual(scanner.scan(),0)
        self.assertEqual(scanner.scan(),1)
        self.assertEqual(scanner.scan(),0)
        row=core.jobs()[0]
        self.assertEqual(row['status'],'waiting')
        with self.assertRaises(ValueError): core.choose(row['id'],'fast',True)
        core.choose(row['id'],'whisperx',True,1)
        self.assertEqual(core.jobs()[0]['summary'],1)
        core.update(row['id'],status='running')
        core.choose(row['id'],'fast')
        self.assertEqual(core.jobs()[0]['engine'],'whisperx')
        core.update(row['id'],status='waiting')
        (source.parent/'.syncthing.partial.wav').write_bytes(b'partial')
        self.assertEqual(scanner.scan(),0)
    def test_mutex(self):
        a=core.Mutex('VoiceDeskTestOnly')
        b=core.Mutex('VoiceDeskTestOnly')
        self.assertTrue(a.acquired)
        self.assertFalse(b.acquired)
        b.close(); a.close()
    def test_real_adapter_with_fake_model(self):
        import desk_engine
        import json
        source=core.ROOT/'fixture.wav'
        source.write_bytes(b'fixture')
        (core.ROOT/'config.json').write_text('{"model":"medium","language":"ru"}',encoding='utf-8')
        with core.connect() as db:
            cur=db.execute("INSERT INTO jobs(fingerprint,source,status,engine,created,updated) VALUES (?,?, 'running','fast',0,0)",(core.fingerprint(source),str(source)))
            job_id=cur.lastrowid
        class Model:
            def __init__(self,*args,**kwargs): pass
            def transcribe(self,*args,**kwargs):
                return iter([SimpleNamespace(start=0,end=2,text='Проверка записи.')]),SimpleNamespace(duration=2)
        with patch.dict('sys.modules',{'faster_whisper':SimpleNamespace(WhisperModel=Model)}):
            desk_engine.run(job_id)
        row=next(r for r in core.jobs() if r['id']==job_id)
        result=Path(row['output'])
        self.assertTrue((result/'transcript.json').exists())
        self.assertFalse((result/'summary.md').exists())
        payload=json.loads((result/'transcript.json').read_text(encoding='utf-8'))
        self.assertEqual(payload['segments'][0]['text'],'Проверка записи.')
        with core.connect() as db:
            db.execute('DELETE FROM jobs WHERE id=?',(job_id,))
    def test_ui(self):
        async def scenario():
            app=VoiceDesk()
            async with app.run_test(size=(110,40)) as pilot:
                await pilot.pause()
                self.assertIsNotNone(app.selected)
                await pilot.press('2')
                await pilot.pause()
                self.assertIsInstance(app.screen,Options)
                await pilot.click('#no')
                await pilot.pause()
                self.assertEqual(core.jobs()[0]['summary'],0)
                self.assertEqual(core.jobs()[0]['status'],'draft')
                await pilot.press('ctrl+enter')
                await pilot.pause()
                self.assertEqual(core.jobs()[0]['status'],'queued')
                app.save_screenshot(str(core.ROOT/'preview.svg'))
        asyncio.run(scenario())

if __name__=='__main__': unittest.main()
