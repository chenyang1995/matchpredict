import unittest,copy,tempfile
from pathlib import Path
from datetime import timedelta
import beidan
from official_results import EPOCH,EPOCH_START
META={"research_epoch":EPOCH,"epoch_started_at":EPOCH_START}
import north_paper_combo as n
import north_paper_store as store
NOW=n.when("2026-12-24T16:00:00+08:00")
def fixture(i,market="handicap"):
    uid=f"demo-{i}";line=0
    rates=[3.,.25,-.08]
    opts=beidan.OPTIONS[market];md=beidan.model_distributions(*rates,line)[market]
    # Synthetic, exaggerated prices are only for unit coverage, not real payout.
    first=max(opts,key=md.get);sp={k:(4.0 if k==first else 9.0)for k in opts}
    q,_=n.shares(sp,opts)
    r={"id":uid,"issue":"DEMO","date":"2026-12-24","cutoff":"2026-12-24T20:00:00+08:00","home":f"H{i}","away":f"A{i}","no":i,"line":line,"status":"selling","markets":{market:{"status":"selling","ref_sp":sp,"preclose_sp":{k:str(v) for k,v in sp.items()},"observed_at":NOW.isoformat()}}}
    p={**META,"id":uid,"date":r["date"],"issue":r["issue"],"cutoff":r["cutoff"],"captured_at":(NOW-timedelta(minutes=30)).isoformat(),"version":beidan.MODEL_VERSION,"pre_match_line":line,"rates":rates,"markets":{market:{"kind":"dc20_market80","sp_observed_at":(NOW-timedelta(minutes=30)).isoformat(),"ref_sp":sp.copy(),"p":{k:round(100*(.2*md[k]+.8*q[k]),2)for k in opts}}}}
    return r,p
def result(fixtures):
    return n.report({**META,"has_errors":False,"updated_at":NOW.isoformat()},{**META,"fixtures":{r["id"]:r for r,p in fixtures},"predictions":{p["id"]:p for r,p in fixtures}},NOW,beidan.OPTIONS,beidan.model_distributions)
class North(unittest.TestCase):
    def test_empty_stale_and_no_lock(self):
        x=n.report({"has_errors":True,"updated_at":NOW.isoformat()},{"fixtures":{},"predictions":{}},NOW,beidan.OPTIONS,beidan.model_distributions);self.assertEqual(x["state"],"stale")
        x=result([]);self.assertEqual(x["groups"],[]);self.assertEqual(x["validated_matches"],0)
    def test_only_same_market_and_no_duplicate(self):
        fixtures=[fixture(1),fixture(2),fixture(3,"goals"),fixture(4,"goals")]
        x=result(fixtures);self.assertTrue(x["independent_observations"])
        for g in x["groups"]:
            self.assertIn(g["size"],(2,3));self.assertEqual(g["stake"],100)
            self.assertTrue(all(l["market"]==g["market"]for l in g["legs"]));self.assertEqual(len({l["fixture_id"]for l in g["legs"]}),g["size"])
            self.assertTrue(g["floating_sp"] and g["research_only"])
        # No cross-market group even if same-market pair cannot be formed.
        x=result([fixture(1),fixture(2,"goals")]);self.assertEqual(x["groups"],[])
    def test_changed_sp_and_no_second_snapshot(self):
        r,p=fixture(1)
        r["markets"]["handicap"]["ref_sp"]["0"]=.5
        self.assertEqual(n.leg_candidates(r,p,NOW,NOW,beidan.OPTIONS,beidan.model_distributions)[0],[])
        r,p=fixture(1);p["captured_at"]=NOW.isoformat()
        self.assertEqual(n.leg_candidates(r,p,NOW,NOW,beidan.OPTIONS,beidan.model_distributions)[1],"need_second_sp_snapshot")
    def test_lineup_revision_changes_invalidate(self):
        r,p=fixture(1);r["research_lineup_revision"]="new-xi";p["research_lineup_revision"]="old-xi"
        self.assertEqual(n.leg_candidates(r,p,NOW,NOW,beidan.OPTIONS,beidan.model_distributions)[1],"lineup_changed_recompute_required")
    def test_missing_line_or_model(self):
        r,p=fixture(1);del p["pre_match_line"];self.assertEqual(n.leg_candidates(r,p,NOW,NOW,beidan.OPTIONS,beidan.model_distributions)[0],[])
        r,p=fixture(1);p["rates"]=None;self.assertEqual(n.leg_candidates(r,p,NOW,NOW,beidan.OPTIONS,beidan.model_distributions)[0],[])
    def test_floating_settlement_only_and_fixed_budget(self):
        # Construct explicitly fictional group to test the ledger; never a real forecast.
        f1,f2=fixture(1),fixture(2)
        x=result([f1,f2])
        # If conservative filter rejects arbitrary synthetic quotes, use a pure
        # fictional ledger record for settlement arithmetic tests, not an observation.
        legs=[]
        for r,p in (f1,f2):
            legs.append({"fixture_id":r["id"],"day":r["date"],"issue":r["issue"],"market":"handicap","cutoff":r["cutoff"],"snapshot_at":NOW.isoformat(),"selections":["3"],"current_sp":[999.],"preclose_sp":{"3":"999"}})
        g={"day":"2026-12-24","issue":"DEMO","size":2,"market":"handicap","stake":100,"research_only":True,"floating_sp":True,"legs":legs}
        x={**META,"version":n.VERSION,"state":"research_only","at":NOW.isoformat(),"groups":[g]}
        with tempfile.TemporaryDirectory()as tmp:
            db=store.connect(Path(tmp)/"north.sqlite")
            self.assertEqual(store.lock_report(db,x,NOW),1);self.assertEqual(store.lock_report(db,x,NOW),0)
            final={l["fixture_id"]:{"id":l["fixture_id"],"issue":"DEMO","cutoff":l["cutoff"],"markets":{"handicap":{"fixture_id":l["fixture_id"],"issue":"DEMO","market":"handicap","official_confirmation":True,"source":beidan.xml_url("DEMO",200),"status":"settled","winning":"3","draw_sp":"2.0","confirmed_at":"2026-12-24T23:00:00+08:00"}}} for l in legs}
            self.assertEqual(store.settle(db,final,n.when("2026-12-25T01:00:00+08:00")),1)
            s=next(iter(store.summary(db).values()));self.assertEqual(s["net"],160.);self.assertEqual(s["stake"],100);self.assertFalse(s["minimum_sample_met"])
            db.close()
if __name__=="__main__":unittest.main()
