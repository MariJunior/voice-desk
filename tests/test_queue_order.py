import os
import tempfile
import unittest

TEMP=tempfile.TemporaryDirectory(prefix='voice-order-')
os.environ['VOICE_DESK_ROOT']=TEMP.name
import desk_core as c

class OrderTests(unittest.TestCase):
    def test_order_and_selection(self):
        with c.connect() as db:
            for i in range(1,5):
                db.execute("INSERT INTO jobs(id,fingerprint,source,status) VALUES (?,?,?,'waiting')",(i,str(i),f'{i}.wav'))
        c.choose(1,'fast')
        c.choose(2,'whisperx',True,1)
        self.assertFalse(any(r['status']=='queued' for r in c.jobs()))
        c.move(2,-1)
        self.assertEqual([r['id'] for r in c.jobs() if r['status']=='draft'],[2,1])
        self.assertEqual(c.start_queue(),2)
        with c.connect() as db:
            next_id=db.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY COALESCE(position,id*1024),id LIMIT 1").fetchone()[0]
        self.assertEqual(next_id,2)
        c.update(2,status='running')
        c.move(2,1)
        c.defer(2)
        self.assertEqual(next(r for r in c.jobs() if r['id']==2)['status'],'running')
        c.choose(3,'fast')
        self.assertEqual(next(r for r in c.jobs() if r['id']==3)['status'],'draft')
        c.defer(3)
        self.assertEqual(c.start_queue(),0)
        self.assertEqual(next(r for r in c.jobs() if r['id']==4)['status'],'waiting')
        self.assertEqual([r['id'] for r in c.jobs() if r['status']=='queued'],[1])

if __name__=='__main__': unittest.main()
