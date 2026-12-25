import unittest,tempfile,copy
from unittest.mock import patch
from datetime import datetime,timedelta
from pathlib import Path
import official_results as o
import beidan as b
import north_paper_store as n
import north_paper_combo as combo
import pipeline
from test_beidan import source

NOW=o.when("2026-12-24T16:00:00+08:00")
CUT=o.when("2026-12-24T19:00:00+08:00")
FINAL=o.when("2026-12-24T23:00:00+08:00")
EPOCH={"research_epoch":o.EPOCH,"epoch_started_at":o.EPOCH_START}
class Official(unittest.TestCase):
    def jc(self):
        row={"api_fixture_id":"123","match_no":"周四001","home":"主","away":"客","kickoff":"2026-12-24 19:30","cutoff":"2026-12-24 19:00"}
        final={**row,"issue":"2026-12-24","status":"settled","result":"平","score":"1:1","half":"0:1","official_confirmation":True,"confirmed_at":FINAL.isoformat(),"result_source":"https://www.sporttery.cn/jc/zqsgkj/"}
        return row,final
    def test_official_identity_and_confirmation(self):
        row,r=self.jc();self.assertIsNotNone(o.confirmed_jc(row,{"123":r},FINAL))
        for bad in (dict(r,official_confirmation=False),dict(r,result="主胜"),dict(r,result_source="https://sporttery.cn.example.org/x"),dict(r,confirmed_at=NOW.isoformat()),dict(r,status="postponed")):
            self.assertIsNone(o.confirmed_jc(row,{"123":bad},FINAL))
        self.assertIsNone(o.confirmed_jc(dict(row,home="不符"),{"123":r},FINAL))
        void=dict(r,status="void",score=None,half=None,result=None);self.assertEqual(o.confirmed_jc(row,{"123":void},FINAL)["status"],"void")
    def test_pipeline_unverified_pending_and_idempotent(self):
        row,r=self.jc()
        h={"draws":[dict(row)],"primary":[dict(row,pick=["平"])]}
        ledger={"orders":[]}
        with patch("official_results.load_jc_results",return_value={}),patch.object(pipeline,"api_get",side_effect=AssertionError("no secondary API")):
            self.assertEqual(pipeline.settle(h,ledger,"fake"),0)
        self.assertNotIn("result",h["draws"][0])
        with patch("official_results.load_jc_results",return_value={"123":r}),patch.object(pipeline,"now_cst",return_value=FINAL):
            self.assertEqual(pipeline.settle(h,ledger,None),1);self.assertEqual(pipeline.settle(h,ledger,None),0)
        self.assertTrue(h["draws"][0]["official_confirmation"]);self.assertEqual(h["draws"][0]["score"],"1:1")
    def test_unverified_archive_gets_corrected_only_by_official_evidence(self):
        row,r=self.jc()
        stale=dict(row,score="9:0",result="主胜",settled=True,void=False,official_confirmation=False,hit=True)
        h={"draws":[dict(stale)],"primary":[dict(stale,pick=["平"])]}
        with patch("official_results.load_jc_results",return_value={"123":r}),patch.object(pipeline,"now_cst",return_value=FINAL):
            self.assertEqual(pipeline.settle(h,{"orders":[]},None),1)
            self.assertEqual(pipeline.settle(h,{"orders":[]},None),0)
            self.assertEqual(h["primary"][0]["score"],"1:1")
            self.assertTrue(h["primary"][0]["hit"])
            self.assertTrue(pipeline.stored_jc_result_valid(h["draws"][0]))
        clean=pipeline.safe_public_history_result(stale)
        self.assertFalse(clean["settled"])
        self.assertNotIn("score",clean)
        self.assertEqual(stale["score"],"9:0")

    def test_waiting_results_do_not_claim_failure_or_new_data(self):
        board={"beijing_now":"2026-12-25 12:00"}
        pipeline.update_health(board,{"health":{"last_success":"2026-12-25 10:00"}},0,{"results":{"ok":False,"status":"waiting","message":"no new result"}})
        self.assertEqual(board["health"]["status"],"等待赛果")
        self.assertEqual(board["health"]["last_success"],"2026-12-25 10:00")

    def test_public_parlay_provenance_rejects_missing_and_duplicate_identity(self):
        row,r=self.jc()
        def leg(i):
            return {**row,**EPOCH,"api_fixture_id":str(i),"official_match_id":str(i),
                    "sale_verified":True,"quote_at":NOW.isoformat(),"sale_source_at":NOW.isoformat(),"forecast_at":NOW.isoformat(),
                    "forecast_version":150,"forecast_revision":"synthetic","locked_at":NOW.isoformat()}
        legs=[leg(123),leg(124)]
        proof=[{**o.provenance(r),"api_fixture_id":l["api_fixture_id"]} for l in legs]
        ticket={**EPOCH,"legs":legs,"settled":True,"hit":True,"official_confirmation":True,"official_results":proof}
        self.assertTrue(pipeline.stored_ticket_valid(ticket,FINAL))
        bad=dict(ticket,official_results=[proof[0],proof[0]])
        self.assertFalse(pipeline.stored_ticket_valid(bad,FINAL))
        self.assertFalse(pipeline.safe_public_ticket(bad)["settled"])
        self.assertTrue(bad["settled"])

    def test_north_raw_observation_and_no_backfill(self):
        issue="26128";sources={g:source(issue,g,cutoff=b.stamp(CUT)) for g in b.MARKETS}
        board,h,ledger=b.update({issue:sources},[issue],NOW)
        self.assertTrue(o.active_epoch(board));self.assertTrue(o.active_epoch(h));self.assertTrue(o.active_epoch(ledger))
        p=next(iter(h["predictions"].values()));self.assertEqual(p["markets"]["handicap"]["preclose_sp"]["3"],"3")
        self.assertEqual(p["markets"]["handicap"]["sp_observed_at"],NOW.isoformat())
        settled=source(issue,200,"已开奖","3:2","1:0",{"1":-3.021934},cutoff=b.stamp(CUT),drawed=True)
        self.assertEqual(next(iter(b.parse_market(settled,issue,200,NOW).values()))["status"],"pending")
        confirmed=next(iter(b.parse_market(settled,issue,200,FINAL).values()))["market"]
        self.assertTrue(confirmed["official_confirmation"]);self.assertEqual(confirmed["confirmed_at"],FINAL.isoformat())
        self.assertEqual(confirmed["draw_sp"],"3.021934");self.assertEqual(confirmed["preclose_sp"],{})
        self.assertEqual(b.capture(next(iter(h["fixtures"].values())),{},FINAL),None)
    def test_north_private_replays(self):
        issue="26128";legs=[];results={}
        for i in range(2):
            fid=f"{issue}-{i}"
            legs.append({"fixture_id":fid,"day":"2026-12-24","issue":issue,"market":"handicap","cutoff":CUT.isoformat(),"snapshot_at":NOW.isoformat(),"preclose_sp":{"3":"9.99"},"selections":["3"],"route":"A"})
            results[fid]={"id":fid,"issue":issue,"cutoff":CUT.isoformat(),"markets":{"handicap":{"status":"settled","official_confirmation":True,"fixture_id":fid,"issue":issue,"market":"handicap","source":b.xml_url(issue,200),"draw_sp":"2.0","winning":"3","confirmed_at":FINAL.isoformat()}}}
        g={"day":"2026-12-24","issue":issue,"size":2,"market":"handicap","stake":100,"research_only":True,"floating_sp":True,"legs":legs}
        report={**EPOCH,"version":combo.VERSION,"state":"research_only","at":NOW.isoformat(),"groups":[g]}
        with tempfile.TemporaryDirectory() as temp:
            db=n.connect(Path(temp)/"north.sqlite")
            self.assertEqual(n.lock_report(db,report,NOW),1);self.assertEqual(n.lock_report(db,report,NOW),0)
            bad=copy.deepcopy(results);bad[legs[0]["fixture_id"]]["markets"]["handicap"]["official_confirmation"]=False
            self.assertEqual(n.settle(db,bad,FINAL),0);self.assertEqual(n.settle(db,results,FINAL),1);self.assertEqual(n.settle(db,results,FINAL),0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM north_leg_replays").fetchone()[0],2)
            self.assertEqual(db.execute("SELECT final_draw_sp,confirmed_at FROM north_leg_replays LIMIT 1").fetchone(),("2.0",FINAL.isoformat()))
            stats=next(iter(n.summary(db).values()));self.assertEqual(stats["net"],160);self.assertEqual(stats["route_hits"]["A"],{"count":2,"hit":2})
            db.close()
if __name__=="__main__":unittest.main()
