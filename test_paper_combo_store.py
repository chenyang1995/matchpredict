import tempfile,unittest
from pathlib import Path
from datetime import timedelta
import paper_combo as p
import paper_combo_store as st
from test_paper_combo import NOW,board,fixture
class Ledger(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=st.connect(Path(self.tmp.name)/"private.sqlite")
    def tearDown(self):self.db.close();self.tmp.cleanup()
    def test_lock_write_once_and_fixed_simulation(self):
        rep=p.report(board([fixture(1),fixture(2,"ttg")]),NOW)
        self.assertEqual(st.lock_report(self.db,rep,NOW),1)
        self.assertEqual(st.lock_report(self.db,rep,NOW),0)
        import copy
        revised=copy.deepcopy(rep);revised["groups"][0]["legs"][0]["input_revision"]="synthetic-new-xi"
        self.assertEqual(st.lock_report(self.db,revised,NOW),0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM observation_revisions").fetchone()[0],2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM locks").fetchone()[0],1)
        g=rep["groups"][0]
        ft={l["fixture_id"]:{"status":"FT","confirmed_at":"2026-12-25T01:00:00+08:00","home_goals":2,"away_goals":1}for l in g["legs"]}
        self.assertEqual(st.settle(self.db,ft,p.when("2026-12-25T02:00:00+08:00")),1)
        s=next(iter(st.summary(self.db).values()))
        self.assertEqual(s["stake"],100);self.assertEqual(s["independent_fixtures"],2)
        self.assertFalse(s["minimum_sample_met"]);self.assertTrue(s["research_only"])
    def test_reject_late_and_in_project_ledger(self):
        rep=p.report(board([fixture(1),fixture(2)]),NOW)
        self.assertEqual(st.lock_report(self.db,rep,NOW+timedelta(minutes=6)),0)
        with self.assertRaises(ValueError):st.connect(Path(__file__).with_name("never.sqlite"))
if __name__=="__main__":unittest.main()
