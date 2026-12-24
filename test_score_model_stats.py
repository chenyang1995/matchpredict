import unittest
from datetime import timedelta
from score_model_stats import compute
from research_epoch import START,META
from pacecal_shadow import MODEL_ID

def fixture():
 at=START+timedelta(minutes=1);kick=at+timedelta(hours=1)
 r={**META,"kickoff":kick.strftime("%Y-%m-%d %H:%M"),"match_no":"周四001","home":"示例甲","away":"示例乙",
    "official_match_id":"synthetic-1","api_fixture_id":1,"sale_verified":True,"cutoff":(kick-timedelta(minutes=5)).isoformat(),
    "quote_at":at.isoformat(),"sale_source_at":at.isoformat(),"forecast_at":at.isoformat(),"locked_at":at.isoformat(),
    "forecast_version":150,"forecast_revision":"synthetic-v150"}
 result={**r,"score":"5:3","result":"主胜","settled":True,"official_confirmation":True,"official_issue":"synthetic-issue",
         "result_source":"https://www.sporttery.cn/","confirmed_at":(kick+timedelta(hours=2)).isoformat()}
 return r,result,kick+timedelta(hours=3)

class Stats(unittest.TestCase):
 def test_7plus_and_paired_version(self):
  r,result,now=fixture()
  h={"draws":[result],
     "market_locks":[{**r,"goal":{"span":6,"baseline_span":2,"source":"model","model_version":MODEL_ID,"at":r["locked_at"]}}],
     "score_locks":[{**r,"picks":[[5,3,10],[3,3,9],[4,3,8]],"baseline_picks":[[1,0,10],[2,1,9],[1,1,8]],"model_version":MODEL_ID,"at":r["locked_at"]}]}
  o=compute(h,now);self.assertEqual(o["models"][MODEL_ID]["进球区间"]["hits"],1);self.assertEqual(o["paired"]["进球区间"],{"n":1,"old_hits":0,"new_hits":1})
  self.assertEqual(o["paired"]["比分前三"],{"n":1,"old_hits":0,"new_hits":1})
 def test_post_match_rejected(self):
  r,result,now=fixture()
  h={"draws":[result],"market_locks":[{**r,"goal":{"span":2,"source":"model","at":result["confirmed_at"]}}]}
  self.assertEqual(compute(h,now)["models"],{})
 def test_legacy_stale_and_malformed_rejected(self):
  r,result,now=fixture()
  valid={**r,"picks":[[5,3,10]],"at":r["locked_at"],"model_version":MODEL_ID}
  old={**valid,"research_epoch":"V149"}
  stale={**valid,"at":(START+timedelta(minutes=20)).isoformat()}
  duplicate={**valid,"picks":[[5,3,10],[5,3,9]]}
  self.assertEqual(compute({"draws":[result],"score_locks":[old,stale,duplicate,{}]},now)["models"],{})
 def test_unofficial_and_mismatched_result_remain_pending(self):
  r,result,now=fixture()
  lock={**r,"picks":[[5,3,10]],"at":r["locked_at"],"model_version":MODEL_ID}
  for altered in ({**result,"official_confirmation":False},{**result,"official_match_id":"other"},{**result,"result_source":"https://example.com/"},{**result,"confirmed_at":r["locked_at"]}):
   o=compute({"draws":[altered],"score_locks":[lock]},now)
   self.assertEqual(o["models"][MODEL_ID]["比分首选"],{"hits":0,"settled":0,"pending":1})
 def test_same_official_id_cannot_double_count(self):
  r,result,now=fixture()
  lock={**r,"picks":[[5,3,10]],"at":r["locked_at"],"model_version":MODEL_ID}
  other={**lock,"api_fixture_id":2}
  o=compute({"draws":[result],"score_locks":[lock,other]},now)
  self.assertEqual(o["models"][MODEL_ID]["比分首选"],{"hits":1,"settled":1,"pending":0})
  o=compute({"draws":[result,{**result,"api_fixture_id":2}],"score_locks":[lock,other]},now)
  self.assertEqual(o["models"][MODEL_ID]["比分首选"],{"hits":0,"settled":0,"pending":1})
if __name__=="__main__":unittest.main()
