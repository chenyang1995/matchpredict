"""Offline consistency and source tests: no network and no historical rewrites."""
import datetime as dt
import unittest

import goals
from match_analysis import percentages, score_markets
from pacecal_runtime import apply, grid, proposal, provenance, MODEL_ID
from pacecal_shadow import fit_pace, snapshot
from pipeline import tau


class Sources(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime(2026,12,24,tzinfo=dt.timezone.utc)
        self.kick = self.now + dt.timedelta(hours=2)
        self.rows=[(i%8,(i+1)%8,1+i%3,i%2,self.now-dt.timedelta(days=i+2)) for i in range(120)]
        self.base=score_markets(1.5,1.,-.08,-1,tau,[.62,.23,.15])
        self.doc=snapshot(grid(1.5,1.,-.08,tau),fit_pace(self.rows,self.now),0,1,self.now,self.kick)
        self.new=proposal({"same_league":True,"hist_games":self.rows},0,1,1.5,1.,-.08,self.kick,self.now,tau)
        self.assertIsNotNone(self.new)

    def test_joint_projection_and_export(self):
        totals=[0.]*8
        joint=self.doc["score_matrix"]
        for h,row in enumerate(joint):
            for a,p in enumerate(row):totals[min(h+a,7)]+=p
        for actual,expected in zip(totals,self.doc["totals"]):self.assertAlmostEqual(actual,expected,places=11)
        self.assertGreater(totals[7],0.)
        self.assertEqual(self.new["totals"],percentages(totals))
        self.assertEqual(self.new["low"],round(sum(self.new["totals"][:3]),1))
        span=self.new["span"]
        self.assertEqual(self.new["span_pct"],round(sum(self.new["totals"][span:span+2]),1))
        for h,a,p in self.new["scores"]:self.assertEqual(p,round(100*joint[h][a],1))
        out=apply(self.base,self.new)
        self.assertEqual(out["score_total_source"],MODEL_ID)
        self.assertEqual(out["score_model_status"],"experimental")
        for k in ("handicap","line","ties","expected","direction_expected","both_no_draw","handicap_source","direction_source"):
            self.assertEqual(out[k],self.base[k])
        self.assertEqual(out["score_expected"],self.new["independent_expected"])
        self.assertEqual(out["legacy_score_goals"]["scores"],self.base["scores"])
        # Running provenance or applying a new view cannot overwrite the original baseline snapshot.
        self.assertEqual(apply(out,self.new)["legacy_score_goals"],out["legacy_score_goals"])
        fixture={"home":"甲","away":"乙","kickoff":self.kick.isoformat(),"match_no":"周四001","analysis":out}
        estimate=goals.build([fixture],[])[0]["estimate"]
        self.assertEqual(estimate["expected"],out["score_expected"])
        self.assertEqual(estimate["direction_expected"],self.base["expected"])
        self.assertEqual(estimate["score_total_source"],MODEL_ID)
        self.assertEqual(estimate["expected_source"],MODEL_ID)

    def test_legacy_dc_fallback_checks_every_adjacent_goal_bucket(self):
        # Synthetic high-goal case: 6 and 7+ must be eligible just like the
        # independent PaceCal and direct market implementations.
        for outcome in (None,[.45,.1,.45]):
            x=score_markets(4.0,4.0,-.08,None,tau,outcome)
            self.assertEqual(len(x["totals"]),8)
            self.assertAlmostEqual(sum(x["totals"]),100)
            self.assertEqual(x["span"],6)
            self.assertEqual(x["span_pct"],round(sum(x["totals"][6:]),1))
            self.assertEqual(x["low"],round(sum(x["totals"][:3]),1))
            self.assertNotIn("score_model",x)
            self.assertEqual(x["score_model_status"],"legacy")

    def test_fallback_sources_and_missing_expectation(self):
        old=provenance(self.base)
        self.assertEqual(old["score_model_status"],"legacy")
        self.assertEqual(old["score_expected"],self.base["expected"])
        fixture={"home":"甲","away":"乙","kickoff":self.kick.isoformat(),"match_no":"周四001",
                 "analysis":{"score_model":MODEL_ID,"totals":self.new["totals"],"expected":[1.5,1.]}}
        est=goals.build([fixture],[])[0]["estimate"]
        self.assertIsNone(est["expected"]);self.assertEqual(est["direction_expected"],[1.5,1.])
        market=goals.market_totals({f"s{i}":2+i for i in range(8)})
        self.assertEqual(market["score_total_source"],"market-eight-outcome")
        self.assertNotIn("scores",market)
        self.assertNotIn("score_expected",market)
        tail=goals.market_totals({f"s{i}":1.5 if i in (6,7) else 99 for i in range(8)})
        self.assertEqual(tail["span"],6)
        self.assertEqual(tail["span_pct"],round(sum(tail["totals"][6:]),1))


if __name__=="__main__":unittest.main()
