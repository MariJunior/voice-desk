import asyncio
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

TEST_ROOT=tempfile.TemporaryDirectory(prefix='voice-desk-test-')
os.environ['VOICE_DESK_ROOT']=TEST_ROOT.name
import desk_core as core
from voice_desk import VoiceDesk, Options, UrlDialog

class QueueTests(unittest.TestCase):
    def test_model_picker_keyboard_and_summary_without_diarization(self):
        from textual.widgets import Select, Static
        from voice_desk import MODEL_LABELS
        source=core.ROOT/'incoming'/'picker.wav'
        source.parent.mkdir(exist_ok=True)
        source.write_bytes(b'picker-test')
        job_id,_=core.register_source(source)
        async def scenario():
            app=VoiceDesk()
            app.selected=job_id
            async with app.run_test(size=(110,40)) as pilot:
                await pilot.pause()
                await pilot.press('1')
                await pilot.pause()
                self.assertIsInstance(app.screen,Options)
                await pilot.press('enter','end','enter')
                await pilot.pause()
                self.assertEqual(app.screen.query_one('#asr-model',Select).value,'whisper-small')
                self.assertIn('Лёгкий',str(app.screen.query_one('#model-help',Static).render()))
                app.screen.query_one('#summary-model',Select).value='qwen3.5:4b'
                await pilot.click('#yes')
                await pilot.pause()
                row=next(row for row in core.jobs() if row['id']==job_id)
                self.assertEqual((row['engine'],row['asr_profile'],row['summary'],row['summary_model']),('fast','whisper-small',1,'qwen3.5:4b'))
                core.defer(job_id)
        asyncio.run(scenario())

    def test_resume_preserves_recipe(self):
        source=core.ROOT/'incoming'/'resume.wav'
        source.parent.mkdir(exist_ok=True)
        source.write_bytes(b'RIFF-resume')
        with core.connect() as db:
            cur=db.execute("INSERT INTO jobs(fingerprint,source,status,engine,summary,speakers,stage,created,updated) VALUES (?,?,'interrupted','whisperx',1,3,'old stage',0,0)",(core.fingerprint(source),str(source)))
            job_id=cur.lastrowid
        core.resume(job_id)
        row=next(r for r in core.jobs() if r['id']==job_id)
        self.assertEqual((row['status'],row['engine'],row['summary'],row['speakers']),('queued','whisperx',1,3))
        self.assertIn('контрольной точки',row['stage'])

    def test_summary_reuses_completed_chunks(self):
        import json
        import summary
        folder=core.ROOT/'summary-test'
        folder.mkdir(exist_ok=True)
        transcript=folder/'transcript.json'
        transcript.write_text(json.dumps({'language':'ru','segments':[{'start':0,'speaker':'SPEAKER_00','text':'Один.'},{'start':1,'speaker':'SPEAKER_01','text':'Два.'}]},ensure_ascii=False),encoding='utf-8')
        config=dict(summary.DEFAULT_CONFIG,chunk_characters=35,model='test-model')
        calls=[]
        def interrupted(cfg,system,user):
            calls.append(user)
            if len(calls)==2:
                raise ConnectionError('stop')
            return 'note-one'
        with patch.object(summary,'chat',interrupted):
            with self.assertRaises(ConnectionError):
                summary.summarize(transcript,config)
        resumed=[]
        with patch.object(summary,'chat',lambda cfg,system,user: resumed.append(user) or ('final' if 'ПРОМЕЖУТОЧНЫЕ' in user else 'note-two')):
            summary.summarize(transcript,config)
        self.assertEqual(len(resumed),2)  # unfinished chunk plus final synthesis
        self.assertTrue((folder/'summary.md').is_file())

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
        core.choose(row['id'],'fast',True,asr_profile='whisper-small',summary_model='qwen3.5:4b')
        self.assertEqual(core.jobs()[0]['summary_model'],'qwen3.5:4b')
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
        self.assertEqual(result.name,f'fixture [{job_id}]')
        self.assertTrue((result/'transcript.json').exists())
        self.assertFalse((result/'summary.md').exists())
        payload=json.loads((result/'transcript.json').read_text(encoding='utf-8'))
        self.assertEqual(payload['segments'][0]['text'],'Проверка записи.')
        with core.connect() as db:
            db.execute('DELETE FROM jobs WHERE id=?',(job_id,))
    def test_readable_output_folder(self):
        import desk_engine
        self.assertEqual(desk_engine.output_folder_name(Path('Встреча: UI?.m4a'),42),'Встреча_ UI_ [42]')
    def test_url_import_and_metadata(self):
        import media_import
        import sys
        url='https://video.example.test/watch/42'
        import_id,status=core.add_url_import(url)
        self.assertEqual(status,'queued')
        class FakeYDL:
            def __init__(self,options): self.options=options
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def extract_info(self,url,download):
                info={'id':'42','title':'Доклад: UI?','webpage_url':url,'extractor_key':'Example',
                      'uploader':'Мария','upload_date':'20260915','duration':125}
                if download:
                    target=Path(self.options['paths']['home'])/'source.webm'
                    target.write_bytes(b'webm-audio')
                    for hook in self.options.get('progress_hooks',[]):
                        hook({'status':'finished','downloaded_bytes':10,'total_bytes':10,'info_dict':info})
                return info
        fake_module=SimpleNamespace(YoutubeDL=FakeYDL)
        fake_ffmpeg=core.ROOT/'ffmpeg.exe'; fake_ffmpeg.write_bytes(b'fake')
        with patch.dict(sys.modules,{'yt_dlp':fake_module}), patch.object(media_import,'configure_ffmpeg',return_value=fake_ffmpeg):
            media_import.run(import_id)
        imported=core.url_imports()[0]
        self.assertEqual(imported['status'],'done')
        job=next(row for row in core.jobs() if row.get('origin_url')==url)
        self.assertEqual(job['source_title'],'Доклад: UI?')
        self.assertTrue(Path(job['source']).is_file())
        payload=json.loads(job['metadata_json'])
        self.assertEqual((payload['author'],payload['published']),('Мария','2026-09-15'))
        with self.assertRaises(ValueError):
            core.add_url_import('http://127.0.0.1/private')
    def test_summary_source_block(self):
        import summary
        block=summary.source_block({'source_metadata':{'title':'Доклад','webpage_url':'https://example.test/v','author':'Маша','duration':125}})
        self.assertIn('[Доклад](<https://example.test/v>)',block)
        self.assertIn('2:05',block)
    def test_ui(self):
        async def scenario():
            app=VoiceDesk()
            async with app.run_test(size=(110,40)) as pilot:
                await pilot.pause()
                self.assertIsNotNone(app.selected)
                selected_id=app.selected
                await pilot.press('2')
                await pilot.pause()
                self.assertIsInstance(app.screen,Options)
                await pilot.click('#no')
                await pilot.pause()
                selected=next(row for row in core.jobs() if row['id']==selected_id)
                self.assertEqual(selected['summary'],0)
                self.assertEqual(selected['status'],'draft')
                await pilot.press('ctrl+enter')
                await pilot.pause()
                self.assertEqual(next(row for row in core.jobs() if row['id']==selected_id)['status'],'queued')
                await pilot.press('u')
                await pilot.pause()
                self.assertIsInstance(app.screen,UrlDialog)
                await pilot.press('escape')
                app.save_screenshot(str(core.ROOT/'preview.svg'))
        asyncio.run(scenario())

if __name__=='__main__': unittest.main()
