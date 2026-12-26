import unittest
from datetime import datetime,timedelta
from math import isclose
from copy import deepcopy
import seven_validation as s
import comparison

def sample():
    base=[.46,.29,.25]
    row={"book_odds":{"books":[{"home":2.1,"draw":3.7,"away":3.4},{"home":2.2,"draw":3.5,"away":3.5}]},
        "_needs":{"home":"none","away":"none"},"_harsh":False}
    profiles=[{"xg":1.8,"goals":1.6,"form":.6,"rest":5,"confirmed":True},
              {"xg":1.2,"goals":1.3,"form":.3,"rest":4,"confirmed":True}]
    return base,row,profiles

def fixture(i,full=True):
    at=datetime(2024,1,1,tzinfo=s.CST)+timedelta(days=i//5,hours=i%5)
    p,r,pr=sample()
    v=comparison.forecast(p,r,pr,include_validation=True)
    f=v["validation_features"]
    if not full:f["coverage_status"]["阵容"]="partial"
    return {"api_fixture_id":i+1,"at":at.isoformat(),"kickoff":(at+timedelta(hours=5)).isoformat(),
      "cutoff":(at+timedelta(hours=4)).isoformat(),"sale_verified":True,"official_confirmation":True,
      "official_match_id":str(i+1),"official_issue":"20240101","result_source":"https://www.sporttery.cn/official",
      "forecast_revision":str(i+1),"forecast_version":150,"research_epoch":"synthetic-test",
      "epoch_started_at":"2023-12-01T00:00:00+08:00","locked_at":at.isoformat(),
      "quote_at":at.isoformat(),"sale_source_at":at.isoformat(),"forecast_at":at.isoformat(),
      "confirmed_at":(at+timedelta(hours=7)).isoformat(),
      "market_direction_source":"external_independent_devig_median_v2","new":v["prob"],
      "result":s.LABELS[i%3],"validation_features":f}

class ValidationTests(unittest.TestCase):
    def test_shadow_exactly_preserves_production(self):
        p,r,pr=sample();before=comparison.forecast(p,r,pr);after=comparison.forecast(p,r,pr,include_validation=True)
        feat=after.pop("validation_features")
        self.assertEqual(before,after)
        self.assertEqual(feat["coverage_status"]["战意"],"known_neutral")
        self.assertLess(s.tv(s.combine(s.feature_set(feat)),before["prob"]),1e-8)
        self.assertNotIn("book_odds",feat)
    def test_unknown_not_neutral(self):
        p,r,pr=sample();r["_needs"]={"home":"unknown","away":"none"};pr[0]["confirmed"]=False
        v=comparison.forecast(p,r,pr,include_validation=True)["validation_features"]
        self.assertEqual(v["coverage_status"]["战意"],"missing")
        self.assertEqual(v["coverage_status"]["阵容"],"partial")
        self.assertNotIn("战意",v["vectors"])
    def test_weights_sum_and_single_dimension(self):
        for k,w in s.WEIGHTS.items():
            for delta in (-.05,-.03,.03,.05,-w):
                q=s.shifted_weights(k,delta)
                self.assertAlmostEqual(sum(q.values()),1)
                self.assertAlmostEqual(q[k],w+delta)
                self.assertTrue(all(v>=0 for v in q.values()))
    def test_perturbation_never_invents_missing(self):
        p,r,pr=sample();r["book_odds"]=None;r["_needs"]={}
        f=comparison.forecast(p,r,pr,include_validation=True)["validation_features"]
        p=s.feature_set(f);a=s.perturbations(p)
        self.assertFalse(any(k[0]=="市场" for k in a))
        self.assertEqual(len(a),len(p)*5)
    def test_missing_policy_is_independent(self):
        p,r,pr=sample();r["book_odds"]=None
        f=comparison.forecast(p,r,pr,include_validation=True)["validation_features"];parts=s.feature_set(f)
        self.assertAlmostEqual(sum(s.combine(parts,missing_policy="observed")),1)
        with self.assertRaises(ValueError):s.combine(parts,missing_policy="invent")
    def test_metrics_exact(self):
        self.assertEqual(s.metrics([([1,0,0],0)])["brier"],0)
        self.assertEqual(s.metrics([([1,0,0],0)])["rps"],0)
        self.assertEqual(s.metrics([])["n"],0)
    def test_reject_bad_and_dedup(self):
        good=fixture(1);bad=fixture(2);bad["at"]=bad["kickoff"]
        not_official=fixture(3);not_official["official_confirmation"]=False
        duplicate=deepcopy(good);duplicate["at"]=(s.time(good["at"])+timedelta(minutes=1)).isoformat();duplicate["locked_at"]=duplicate["at"]
        res,rej=s.records({"comparison":[bad,good,not_official],"comparison_revisions":[duplicate]})
        self.assertEqual(len(res),1);self.assertEqual(rej["duplicate_fixture"],1)
    def test_exact_later_revision_separate(self):
        good=fixture(1);old=deepcopy(good);old.pop("validation_features");old["at"]=(s.time(good["at"])-timedelta(minutes=1)).isoformat()
        r=s.study({"comparison":[old],"comparison_revisions":[good]})
        self.assertEqual(r["eligible_count"],1);self.assertEqual(r["exact_component_count"],1)
    def test_bad_component_reconstruction_rejected(self):
        f=fixture(1);f["new"]=[1,0,0]
        report=s.study({"comparison":[f]})
        self.assertEqual(report["exact_component_count"],0)
    def test_small_sample_not_formally_calibrated(self):
        r=s.study({"comparison":[fixture(i) for i in range(19)]})
        self.assertIsNone(r["calibration"]["formal"]);self.assertEqual(r["fully_observed_component_count"],19)
        self.assertEqual(len(r["weight_sensitivity"]),36)
    def test_partial_never_counts_as_complete(self):
        r=s.study({"comparison":[fixture(i,False) for i in range(5)]})
        self.assertEqual(r["fully_observed_component_count"],0)
        self.assertEqual(r["exact_component_count"],5)
    def test_temporal_split_and_calibration_holdout(self):
        rows,_=s.records({"comparison":[fixture(i) for i in range(1000)]})
        tr,ca,te=s.grouped_split(rows)
        self.assertEqual((len(tr),len(ca),len(te)),(600,200,200))
        self.assertLess(tr[-1][3].date(),ca[0][3].date())
        self.assertLess(ca[-1][3].date(),te[0][3].date())
        out=s.calibration_experiment(rows)["formal"]
        self.assertEqual(out["untouched_test"],200)
        self.assertEqual(set(out["metrics"]),{"raw","temperature","multinomial","dirichlet"})
        for result in out["metrics"].values():self.assertEqual(result["n"],200)
    def test_legacy_never_formal(self):
        r=s.study({"comparison":[fixture(i) for i in range(5)]},True)
        self.assertEqual(r["verified_count"],0)
        self.assertIsNone(r["calibration"]["formal"])
    def test_no_unnormalized_or_nan(self):
        for p in ([0,0,0],[1,1,1],[float("nan"),.5,.5],[.7,-.2,.5]):
            with self.assertRaises(ValueError):s.vector(p)

if __name__=="__main__":unittest.main()
