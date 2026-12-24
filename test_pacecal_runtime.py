import unittest,datetime as dt
from pacecal_runtime import *
from pipeline import tau
from pacecal_shadow import conditional_scores,calibrated_totals
UTC=dt.timezone.utc
NOW=dt.datetime(2026,12,24,tzinfo=UTC)
class TestScore(unittest.TestCase):
    def data(self):
        return {"same_league":True,"hist_games":[(i%8,(i+1)%8,1+i%3,i%2,NOW-dt.timedelta(days=i+2))for i in range(120)]}
    def test_only_score_total_update(self):
        original={"scores":[[1,0,14]],"totals":[5,10,20,30,20,10,3,2],"low":35,"span":2,"span_pct":50,"handicap":[10,25,65],"draw":27,"draw_alert":True,"expected":[1.5,1.]}
        new=proposal(self.data(),0,1,1.5,1.,-.08,(NOW+dt.timedelta(hours=2)).isoformat(),NOW,tau,{})
        self.assertIsNotNone(new)
        out=apply(original,new)
        self.assertEqual(out["handicap"],original["handicap"]);self.assertEqual(out["draw_alert"],True);self.assertEqual(out["draw"],27);self.assertEqual(out["expected"],original["expected"])
        self.assertEqual(out["legacy_score_goals"]["scores"],original["scores"]);self.assertAlmostEqual(sum(out["totals"]),100,places=6);self.assertEqual(len(out["scores"]),3)
        self.assertNotEqual(out["scores"],original["scores"])
    def test_fallback_on_cup_unknown_or_previous(self):
        self.assertIsNone(proposal({"same_league":False},0,1,1.5,1.,-.08,NOW+dt.timedelta(hours=1),NOW,tau,{}))
        self.assertIsNone(proposal(self.data(),0,99,1.5,1.,-.08,NOW+dt.timedelta(hours=1),NOW,tau,{}))
        self.assertIsNone(proposal(self.data(),0,1,1.5,1.,-.08,NOW,NOW,tau,{}))
    def test_total_coherence_and_tail(self):
        g=calibrated_totals(3.5);q=conditional_scores(grid(2,1.5,-.08,tau),g);a=[0.]*8
        for h,row in enumerate(q):
            for i,v in enumerate(row):a[min(h+i,7)]+=v
        for x,y in zip(g,a):self.assertAlmostEqual(x,y,places=11)
if __name__=="__main__":unittest.main()
