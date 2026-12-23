import unittest
from copy import deepcopy
from result_repair import apply

class ResultRepairTests(unittest.TestCase):
    def test_only_unique_missing_result_is_repaired(self):
        r={"kickoff":"2026-12-19 04:00","match_no":"周五007","home":"西布罗姆","away":"谢菲联"}
        repair=dict(r,score="2:0",half="1:0",sources=["https://one.example","https://two.example"])
        history={"draws":[dict(r)],"sale":[{"keep":"old_picks"}],"ledger":[{"keep":"old_orders"}]}
        unchanged=deepcopy(history)
        self.assertEqual(apply(history,[repair],"2026-12-23T18:00:00+08:00"),1)
        self.assertEqual(history["draws"][0]["result"],"主胜")
        self.assertEqual(history["draws"][0]["score"],"2:0")
        self.assertFalse(history["draws"][0]["official_confirmation"])
        self.assertEqual(history["sale"],unchanged["sale"])
        self.assertEqual(history["ledger"],unchanged["ledger"])
        self.assertEqual(apply(history,[dict(repair,score="0:2")],"later"),0)
        self.assertEqual(history["draws"][0]["score"],"2:0")

    def test_identity_and_sources_required(self):
        r={"kickoff":"2026-12-19 04:00","match_no":"周五007","home":"西布罗姆","away":"谢菲联"}
        history={"draws":[dict(r)]}
        self.assertEqual(apply(history,[dict(r,away="Other",score="2:0",sources=["a","b"])],"now"),0)
        self.assertEqual(apply(history,[dict(r,score="2:0",sources=["a"])],"now"),0)
        self.assertNotIn("score",history["draws"][0])
