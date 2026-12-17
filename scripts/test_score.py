import unittest
from cut import plan,gaps

def score(*entries):
    rows=[dict(start_sec=i*3+1,end_sec=i*3+2,**r) for i,r in enumerate(entries)]
    rows[0]['score_before']=[0,0]
    return plan({'rallies':rows},len(rows)*3)

class TestScore(unittest.TestCase):
    def test_all(self):
        r=score(*[dict(server=x) for x in 'ABBAAB'])
        self.assertEqual(len(r),6)
        self.assertEqual([x['winner'] for x in r],list('BBAAB?'))
        self.assertEqual(r[4]['after'],'A 2 - 3 B')
        self.assertEqual((r[1]['clip_in'],r[1]['clip_out']),(3.5,5.5))
        self.assertEqual((r[0]['clip_in'],r[-1]['clip_out']),(0.5,17.5))
        self.assertTrue(r[-1]['after'].startswith('REC'))
    def test_let(self):
        r=score(dict(server='A',status='let'),dict(server='A',winner='B'))
        self.assertEqual(r[0]['before'],r[0]['after'])
        self.assertEqual(r[1]['after'],'A 0 - 1 B')
    def test_discontinuity(self):
        for key in ('gap_before','new_game','server_uncertain'):
            r=score(dict(server='A'),{'server':'B',key:True})
            self.assertEqual(r[0]['winner'],'?')
    def test_conflict(self):
        self.assertEqual(score(dict(winner='B'),dict(server='A'))[0]['basis'],'conflict')
    def test_checkpoint(self):
        r=score(dict(server='A'),dict(server=None),dict(server='B',score_before=[4,6],winner='B'))
        self.assertEqual(r[2]['after'],'A 4 - 7 B')
    def test_gaps_and_overlap(self):
        r=score(dict(server='B'),dict(server='B'))
        self.assertEqual(list(gaps(r,6)),[(0,1,1),(2,4,2),(5,6,'EOF')])
        self.assertEqual(r[0]['clip_out']-r[1]['clip_in'],-1)
        self.assertEqual(r[0]['after'],'A 0 - 1 B')
    def test_short_gap_and_edges(self):
        rows=plan({'rallies':[dict(start_sec=0.2,end_sec=1,server='A'),
                              dict(start_sec=1.25,end_sec=2.9,server='B')]},3)
        self.assertEqual([(r['clip_in'],r['clip_out']) for r in rows],[(0,1.5),(0.75,3)])
    def test_reset(self):
        r=score(dict(winner='B'),dict(new_game=True,score_before=[0,0],server='A'))
        self.assertEqual(r[1]['game'],2)
        self.assertEqual(r[1]['before'],'A 0 - 0 B')
    def test_missing_initial(self):
        r=plan(dict(rallies=[dict(start_sec=3,end_sec=4,winner='A')]),10)
        self.assertEqual(r[0]['after'],'REC A 1 - 0 B')
        self.assertEqual((r[0]['clip_in'],r[0]['clip_out']),(2.5,4.5))
    def test_contradictory_score(self):
        with self.assertRaises(ValueError):
            score(dict(server='A'),dict(server='B',score_before=[1,0]))
if __name__=='__main__':
    unittest.main()
