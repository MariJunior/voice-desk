import os
import tempfile
import unittest
from pathlib import Path
TEMP=tempfile.TemporaryDirectory(prefix='voice-reconcile-')
os.environ['VOICE_DESK_ROOT']=TEMP.name
import desk_core as c

class ReconcileTest(unittest.TestCase):
    def test_replacement_and_deletion(self):
        folder=c.ROOT/'incoming'; folder.mkdir()
        source=folder/'sample.wav'; source.write_bytes(b'first')
        scan=c.Scanner(0); scan.scan(); scan.scan()
        first=c.jobs()[0]['id']; c.choose(first,'fast')
        source.write_bytes(b'second-version')
        scan.scan(); scan.scan()
        old=next(r for r in c.jobs() if r['id']==first)
        self.assertEqual(old['status'],'superseded')
        active=[r for r in c.jobs() if r['status']=='waiting']
        self.assertEqual(len(active),1)
        source.unlink(); scan.scan()
        self.assertFalse(any(r['status'] in ('waiting','draft','queued') for r in c.jobs()))

if __name__=='__main__': unittest.main()
