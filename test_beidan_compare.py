import unittest
from unittest.mock import patch
import beidan_compare as c
from official_results import EPOCH,EPOCH_START
META={"research_epoch":EPOCH,"epoch_started_at":EPOCH_START}

class TestCompare(unittest.TestCase):
    def test_common_window_and_independent_buckets(self):
        early={"scope":"open","day":"2026-12-23","kickoff":"2026-12-24 02:00","match_no":"周三001","home":"A","away":"B"}
        later={"at":"2026-12-24T16:00:00+08:00","scope":"open","day":"2026-12-24","kickoff":"2026-12-24 22:00","match_no":"周四001","home":"C","away":"D"}
        j={**META,"mixed_replay":[early,later,later|{"scope":"listed"}],"draws":[]}
        record={"research_epoch":EPOCH,"created_at":"2026-12-24T16:00:00+08:00","date":"2026-12-24","strategy":"方向单向","kind":"dc20_market80","legs":[{"id":"north"}],"settlement":{"status":"settled","cost":100,"return":130,"hit":True}}
        old=record|{"date":"2026-12-23","settlement":{"status":"settled","cost":100,"return":999,"hit":True}}
        baseline=record|{"kind":"market_baseline","settlement":{"status":"settled","cost":100,"return":0,"hit":False}}
        combo=record|{"legs":[{"id":"north"},{"id":"another"}]}
        with patch.object(c.jc,"result_index",return_value={c.jc.key(later):(1,0),c.jc.key(early):(1,0)}),patch.object(c.jc,"variants",return_value=[("had1",1.2,"2026-12-24T11:00")]):
            doc=c.report(j,{**META,"start":"2026-12-24"},{**META,"records":[record,old,baseline,combo]},"2026-12-24")
        row=doc["rows"][0];self.assertEqual(row["jc"]["count"],1);self.assertEqual(row["jc"]["roi"],20)
        self.assertEqual(row["beidan"]["count"],1);self.assertEqual(row["beidan"]["roi"],30)
        self.assertEqual(row["beidan_baseline"]["roi"],-100);self.assertFalse(row["enough"])
if __name__=="__main__":unittest.main()
