import unittest
from datetime import timedelta
from research_epoch import START
from external_consensus_research import consensus,summarize,archived_vector
from unittest.mock import patch
from test_odds_bias_audit import sample,datetime_from
import pipeline
from external_quote_audit import SCHEMA

def evidence(n=8):
    now=START+timedelta(minutes=2)
    audit={"schema":SCHEMA,"eligible":True,"status":"comparable","source_count":n,
           "checked_at":now.isoformat(),"max_age_seconds":0,"max_skew_seconds":0}
    books={"books":[{"home":2.0,"draw":4.0,"away":4.0} for _ in range(n)]}
    return audit,books,now

class Research(unittest.TestCase):
    def test_normalized_median_is_external_only(self):
        a,b,now=evidence()
        r=consensus(a,b,now)
        self.assertEqual(r["probabilities"],{"主胜":0.5,"平":0.25,"客胜":0.25})
        self.assertAlmostEqual(sum(r["probabilities"].values()),1)
        a["official_odds"]={"home":1.05,"draw":20,"away":30}
        self.assertEqual(consensus(a,b,now),r)
        b["books"][-1]={"home":1.02,"draw":20.0,"away":30.0}
        self.assertEqual(consensus(a,b,now),r)
    def test_requires_eight_complete_comparable_sources(self):
        a,b,now=evidence(7)
        self.assertIsNone(consensus(a,b,now))
        a,b,now=evidence()
        b["books"][0]["home"]=1
        self.assertIsNone(consensus(a,b,now))
        a,b,now=evidence()
        a["eligible"]=False
        self.assertIsNone(consensus(a,b,now))
        a,b,now=evidence()
        self.assertIsNotNone(consensus(a,b,now+timedelta(minutes=6)))
        self.assertIsNone(consensus(a,b,now+timedelta(hours=49)))
    def test_same_lock_separate_archive_permissions_and_no_backfill(self):
        row,result,diag,now=sample()
        at=datetime_from(row["locked_at"]);audit,books,_=evidence()
        audit["checked_at"]=at.isoformat()
        current={**row,"model_points":diag["model_points"],"market_points":pipeline.to_points(pipeline.devig(row["odds"])),
                 "pick":["主胜","平"],"single_pick":["主胜"],"external_quote_audit":audit,"book_odds":books}
        h={}
        env={"MATCHPREDICT_PUBLIC_DATA_AUTHORIZED":"true","MATCHPREDICT_EXTERNAL_ODDS_AUDIT_AUTHORIZED":"true"}
        with patch.dict("os.environ",env),patch.object(pipeline,"now_cst",return_value=at):
            pipeline.record_sale(h,[current],"2026-12-24")
        saved=h["sale"][0]
        self.assertEqual(archived_vector(saved),(0.5,0.25,0.25))
        self.assertNotIn("book_odds",saved)
        h["draws"]=[result]
        d=summarize(h,now)
        self.assertEqual(d["paired_settled"],1)
        self.assertAlmostEqual(d["paired_errors"]["external_only"]["brier"],.375)
        h2={}
        with patch.dict("os.environ",{**env,"MATCHPREDICT_EXTERNAL_ODDS_AUDIT_AUTHORIZED":"false"}),patch.object(pipeline,"now_cst",return_value=at):
            pipeline.record_sale(h2,[current],"2026-12-24")
        self.assertNotIn("external_consensus_research",h2["sale"][0])
        with patch.dict("os.environ",env),patch.object(pipeline,"now_cst",return_value=at):
            pipeline.record_sale(h2,[current],"2026-12-24")
        self.assertNotIn("external_consensus_research",h2["sale"][0])
    def test_empty_sample_not_assessed(self):
        d=summarize({},START)
        self.assertEqual(d["status"],"no_paired_settled_samples")
        self.assertTrue(all(v["brier"] is None for v in d["paired_errors"].values()))
        self.assertFalse(d["official_price_used_in_external_estimator"])
if __name__=="__main__":unittest.main()
