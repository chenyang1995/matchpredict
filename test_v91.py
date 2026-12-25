import unittest
import os
from copy import deepcopy
from contextlib import ExitStack
from pathlib import Path
from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch,MagicMock
import pipeline as p
import comparison as c
import validation as v
import build_search
from research_epoch import START,META
from sale_fresh import lock_meta
from test_external_quote_audit import evidence


class Tests(unittest.TestCase):
    def setUp(self):
        self.now=START+timedelta(minutes=1)
        self.row=dict(**META,kickoff=(self.now+timedelta(minutes=55)).strftime("%Y-%m-%d %H:%M"),
                      at=self.now.isoformat(),api_fixture_id=1,home="A",away="B",match_no="周一001",
                      league="联赛",fixture_id="99",handicap="-1",single=True,cutoff=(self.now+timedelta(minutes=50)).isoformat(),
                      official_match_id="99",sale_verified=True,quote_at=self.now.isoformat(),sale_source_at=self.now.isoformat(),
                      forecast_version=150,forecast_at=self.now.isoformat(),forecast_revision="synthetic-v150",locked_at=self.now.isoformat(),odds=dict(
                          home=1.5,draw=3.5,away=5,handicap_home=2,handicap_draw=3,handicap_away=4),
                      new=[.52,.3,.18],result="平")

    def test_replay(self):
        rows=[self.row,dict(self.row,api_fixture_id=2,result="主胜"),dict(self.row,api_fixture_id=3,odds={}),
              dict(self.row,api_fixture_id=4,at=self.row["kickoff"]+"+08:00"),self.row]
        r=v.replay(rows)
        self.assertEqual(r["eligible"],2)
        self.assertEqual((r["single"]["net"],r["single"]["cost"],r["single"]["roi"]),(-50,200,-25))
        self.assertEqual((r["dual"]["net"],r["dual"]["cost"],r["dual"]["roi"]),(50,200,25))
        self.assertEqual(r["pair"]["net"],-100)
        rows[1]["result"]=None
        self.assertEqual(v.replay(rows)["pair"]["pending"],1)
        rows[1]["void"]=True
        self.assertEqual(v.replay(rows)["dual"]["cost"],100)

    def test_goals(self):
        r=dict(self.row,analysis=dict(line=-1,handicap=[55,20,25]),estimate=dict(span=2,low=49,source="model"))
        r.pop("result",None)
        b=dict(primary=[r],goal_fixtures=[r])
        result=lock_meta(r,self.now)|dict(score="3:0",result="主胜",settled=True,official_confirmation=True,official_issue="synthetic-issue",
             result_source="https://www.sporttery.cn/",confirmed_at=(self.now+timedelta(hours=3)).isoformat())
        h={"draws":[result]}
        v.lock_markets(h,b,self.now)
        r["estimate"]["span"]=0
        v.lock_markets(h,b,self.now)
        for k in ["range","size","handicap","firm"]:
            self.assertEqual(v.report(h)[k],[1,1])
        h["draws"][0]["void"]=True
        self.assertEqual(v.report(h)["range"],[0,0])

    def test_main(self):
        r=dict(self.row)
        for field in ("at","new","result","api_fixture_id","forecast_version","forecast_at","forecast_revision","locked_at"):
            r.pop(field,None)
        f={"fixture":{"id":1,"status":{"short":"NS"}},"league":{"id":999},"teams":{"home":{"id":2},"away":{"id":3}}}
        rates=dict(home=dict(attack=0,defense=0),away=dict(attack=0,defense=0),lam_h=1.,lam_a=1.8,rho=-.05,home_adv=.1)
        with ExitStack() as stack:
            # In-memory persistence keeps all actual forecast and pre-sale guard logic active.
            docs={"history.json":{**META,"primary":[],"secondary":[],"parlays":[]},
                  "ledger.json":{**META,"initial":1000,"balance":1000,"invested":0,"payout":0,"orders":[]},
                  "board.json":dict(META)}
            stack.enter_context(patch.object(p,"DATA",MagicMock()))
            stack.enter_context(patch.object(p,"load",side_effect=lambda name,default:deepcopy(docs.get(name,default))))
            stack.enter_context(patch.object(p,"save",side_effect=lambda name,obj:docs.update({name:deepcopy(obj)})))
            stack.enter_context(patch.object(p,"_save_compact"))
            stack.enter_context(patch.object(build_search,"atomic_json"))
            stack.enter_context(patch.dict(os.environ,{"API_FOOTBALL_KEY":"mock","SETTLE_ONLY":"","MATCHPREDICT_PUBLIC_DATA_AUTHORIZED":"true","MATCHPREDICT_OFFICIAL_JC_RESULTS_AUTHORIZED":"false"}))
            had={**r,"match_id":"99","source_at":self.now.isoformat(),"pool_selling":True,"pool_single":True,"pool_combo":True,"had":{"h":1.5,"d":3.5,"a":5}}
            stack.enter_context(patch.object(p.goals,"fetch_pools",return_value={"had":[had]}))
            import external_quote_audit
            quote_loader=stack.enter_context(patch.object(external_quote_audit,"load_authorized",return_value=[]))
            for name,value in dict(now_cst=self.now,fetch_lottery=([r],{"ok":True,"fetched_at":self.now.isoformat()}),fetch_fixtures=([f],[]),
                choose_fixture=f,api_get={"response":[]},http_get=(500,{},b""),weather_for=(None,""),
                league_table=[],prematch_adjust=dict(lam_h=1.,lam_a=1.8),squad_roles={},strength_text="",elo_compare=("",0)).items():
                stack.enter_context(patch.object(p,name,return_value=value))
            stack.enter_context(patch.object(p.RatingBook,"rates",return_value=rates))
            p.main()
            self.assertFalse(p.load("ledger.json",{}).get("orders"))
            opened=p.load("board.json",{})
            self.assertEqual(opened["external_quote_audits"][0]["label"],"报价待核验")
            self.assertEqual(p.load("history.json",{})["external_quote_audits"][0]["label"],"报价待核验")
            self.assertTrue(opened["primary"]+opened["secondary"]+opened["board"])
            self.assertNotIn("external_quote_audit",(opened["primary"]+opened["secondary"]+opened["board"])[0])
            first_locked=deepcopy(p.load("history.json",{})["sale"][0])
            quote_loader.return_value=[evidence(r,f,self.now)]
            p.main()
            history=p.load("history.json",{})
            b=p.load("board.json",{})
            item=(b["primary"]+b["board"])[0]
            locks=history.get("comparison",[])+history.get("comparison_revisions",[])
            pair=next(row for row in locks if row.get("research_input_revision")==item["forecast_revision"])
            self.assertNotIn("old_pick",pair)
            self.assertEqual(item["points"],p.to_points(pair["new"]))
            self.assertEqual(item["pick"],p.rank_triple(pair["new"])[:2])
            locked=history["sale"][0]
            self.assertEqual(locked["probability_archive"]["schema"],"v150-public-three-vectors-v1")
            self.assertEqual(locked["model_points"],item["model_points"])
            self.assertEqual(locked["market_points"],item["market_points"])
            self.assertEqual(locked,first_locked)
            self.assertEqual(item["market_direction_source"],"external_independent_devig_median_v2")
            self.assertIsNotNone(item["external_market_points"])
            self.assertEqual(b["validation"]["live"],{})
            self.assertEqual(item["analysis"]["draw"],item["points"]["平"])
            self.assertFalse(item["qualified"])
            self.assertFalse(p.load("ledger.json",{}).get("orders"))

    def test_recover_only_unique_ids(self):
        h={"draws":[dict(home="伯明翰",away="西汉姆联",kickoff="2026-12-19 20:30")]}
        f=dict(teams=dict(home=dict(name="Birmingham"),away=dict(name="West Ham United")),
               fixture=dict(id=123,date="2026-12-19T12:30:00+00:00"))
        now=p.datetime(2026,12,21,tzinfo=p.CST)
        with patch.object(p,"fetch_fixtures",return_value=([f,dict(f,fixture=dict(f["fixture"],id=124))],[])):
            p.recover_missing(h,"test",now)
            self.assertNotIn("api_fixture_id",h["draws"][0])
        with patch.object(p,"fetch_fixtures",return_value=([f],[])) as request:
            p.recover_missing(h,"test",now)
            request.assert_not_called()
            p.recover_missing(h,"test",now+timedelta(days=1))
            self.assertEqual(h["draws"][0]["api_fixture_id"],123)
