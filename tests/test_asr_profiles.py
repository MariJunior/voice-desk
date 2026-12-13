import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import asr_profiles
from desk_engine import speaker_turns
import summary

class ProfileTests(unittest.TestCase):
    def test_resume_freezes_profile_even_after_defaults_change(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            config=root/'asr-config.json'
            config.write_text(json.dumps({'modes':{'fast':'gigaam-quality'}}))
            job={'fingerprint':'same-file','engine':'fast'}
            with patch.object(asr_profiles,'ROOT',root):
                first=asr_profiles.load_recipe(job,root,{'language':'ru'})
                config.write_text(json.dumps({'modes':{'fast':'whisper-turbo'}}))
                second=asr_profiles.load_recipe(job,root,{'language':'ru'})
            self.assertEqual(first,second)
            self.assertEqual(second['model'],'v4_rnnt')

    def test_old_checkpoint_preserves_original_model(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'asr-config.json').write_text(json.dumps({'modes':{'whisperx':'gigaam-quality'}}))
            (root/'checkpoint-transcribed.json').write_text(json.dumps({'fingerprint':'f','engine':'whisperx','model':'medium'}))
            with patch.object(asr_profiles,'ROOT',root):
                recipe=asr_profiles.load_recipe({'fingerprint':'f','engine':'whisperx'},root,{})
            self.assertEqual((recipe['backend'],recipe['model']),('whisper','medium'))

    def test_explicit_job_override_invalidates_saved_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with patch.object(asr_profiles,'ROOT',root):
                first=asr_profiles.load_recipe({'fingerprint':'f','engine':'fast','asr_profile':'gigaam-quality'},root,{})
                second=asr_profiles.load_recipe({'fingerprint':'f','engine':'fast','asr_profile':'gigaam-fast'},root,{})
            self.assertNotEqual(asr_profiles.cache_key(first),asr_profiles.cache_key(second))

    def test_split_speaker_changes_inside_one_asr_chunk(self):
        segment={'start':5,'end':10,'text':'one two three','words':[
            {'word':'one','start':5,'end':6,'speaker':'A'},
            {'word':'two','start':6,'end':8,'speaker':'B'},
            {'word':'three','start':8,'end':10,'speaker':'A'}]}
        turns=speaker_turns([segment])
        self.assertEqual([r['speaker'] for r in turns],['A','B','A'])
        self.assertEqual([r['start'] for r in turns],[5,6,8])

    def test_long_summary_bounds_final_synthesis(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'transcript.json'
            path.write_text(json.dumps({'segments':[{'start':i,'text':'word '*20} for i in range(10)]}))
            requests=[]
            def chat(config,system,user):
                requests.append(user)
                return 'note '*15 if system==summary.CHUNK_SYSTEM else '# Итоги\nГотово'
            config={**summary.DEFAULT_CONFIG,'chunk_characters':150,'synthesis_characters':300,'model':'test'}
            with patch.object(summary,'chat',chat):
                result=summary.summarize(path,config)
            final=requests[-1].split('ПРОМЕЖУТОЧНЫЕ ИЗВЛЕЧЕНИЯ:\n')[-1]
            self.assertLessEqual(len(final),300)
            self.assertTrue(result.exists())

if __name__=='__main__':unittest.main()
