import unittest
from score_model_stats import compute
class Stats(unittest.TestCase):
 def test_7plus_and_paired_version(self):
  r={"kickoff":"2026-12-23 20:00","match_no":"周三001","home":"示例甲","away":"示例乙"}
  h={"draws":[{**r,"score":"5:3"}],
     "market_locks":[{**r,"goal":{"span":6,"baseline_span":2,"source":"model","model_version":"pacecal","at":"2026-12-23T10:00:00+08:00"}}],
     "score_locks":[{**r,"picks":[[5,3,10],[3,3,9],[4,3,8]],"baseline_picks":[[1,0,10],[2,1,9],[1,1,8]],"model_version":"pacecal","at":"2026-12-23T10:00:00+08:00"}]}
  o=compute(h);self.assertEqual(o["models"]["pacecal"]["进球区间"]["hits"],1);self.assertEqual(o["paired"]["进球区间"],{"n":1,"old_hits":0,"new_hits":1})
  self.assertEqual(o["paired"]["比分前三"],{"n":1,"old_hits":0,"new_hits":1})
 def test_post_match_rejected(self):
  r={"kickoff":"2026-12-23 20:00","match_no":"周三001","home":"示例甲","away":"示例乙"}
  h={"draws":[{**r,"score":"2:1"}],"market_locks":[{**r,"goal":{"span":2,"source":"model","at":"2026-12-23T20:05:00+08:00"}}]}
  self.assertEqual(compute(h)["models"],{})
if __name__=="__main__":unittest.main()
