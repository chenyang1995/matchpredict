import unittest
import os
from contextlib import ExitStack
from pathlib import Path
from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch
import pipeline as p
import comparison as c
import validation as v
import build_search


class Tests(unittest.TestCase):
    def setUp(self):
        self.now=p.now_cst().replace(second=0,microsecond=0)
        self.row=dict(kickoff=(self.now+timedelta(minutes=55)).strftime("%Y-%m-%d %H:%M"),
                      at=self.now.isoformat(),api_fixture_id=1,home="A",away="B",match_no="周一001",
                      league="联赛",fixture_id="99",handicap="-1",single=True,cutoff="",odds=dict(
                          home=1.5,draw=3.5,away=5,handicap_home=2,handicap_draw=3,handicap_away=4),
                      new=[.52,.3,.18],result="平")

    def test_replay(self):
        rows=[self.row,dict(self.row,api_fixture_id=2,result="主胜"),dict(self.row,api_fixture_id=3,odds={}),
              dict(self.row,api_fixture_id=4,at=self.row["kickoff"]+"+08:00"),self.row]
        r=v.replay(rows,"new")
        self.assertEqual(r["eligible"],2)
        self.assertEqual((r["single"]["net"],r["single"]["cost"],r["single"]["roi"]),(-50,200,-25))
        self.assertEqual((r["dual"]["net"],r["dual"]["cost"],r["dual"]["roi"]),(50,200,25))
        self.assertEqual(r["pair"]["net"],-100)
        rows[1]["result"]=None
        self.assertEqual(v.replay(rows,"new")["pair"]["pending"],1)
        rows[1]["void"]=True
        self.assertEqual(v.replay(rows,"new")["dual"]["cost"],100)

    def test_goals(self):
        r=dict(self.row,analysis=dict(line=-1,handicap=[55,20,25]),estimate=dict(span=2,low=49,source="model"))
        b=dict(primary=[r],goal_fixtures=[r])
        h={"draws":[dict(r,score="3:0")]}
        v.lock_markets(h,b,self.now)
        r["estimate"]["span"]=0
        v.lock_markets(h,b,self.now)
        for k in ["range","size","handicap","firm"]:
            self.assertEqual(v.report(h)[k],[1,1])
        h["draws"][0]["void"]=True
        self.assertEqual(v.report(h)["range"],[0,0])

    def test_main(self):
        r=dict(self.row)
        for field in ("at","new","result","api_fixture_id"):
            del r[field]
        f={"fixture":{"id":1,"status":{"short":"NS"}},"league":{"id":999},"teams":{"home":{"id":2},"away":{"id":3}}}
        rates=dict(home=dict(attack=0,defense=0),away=dict(attack=0,defense=0),lam_h=1.,lam_a=1.8,rho=-.05,home_adv=.1)
        with ExitStack() as stack:
            tmp=Path(stack.enter_context(TemporaryDirectory()))
            stack.enter_context(patch.object(p,"DATA",tmp))
            stack.enter_context(patch.object(build_search,"OUT",tmp/"match-search.json"))
            stack.enter_context(patch.dict(os.environ,{"API_FOOTBALL_KEY":"mock","SETTLE_ONLY":""}))
            for name,value in dict(now_cst=self.now,fetch_lottery=([r],{"ok":True}),fetch_fixtures=([f],[]),
                choose_fixture=f,api_get={"response":[]},http_get=(500,{},b""),weather_for=(None,""),
                league_table=[],prematch_adjust=dict(lam_h=1.,lam_a=1.8),squad_roles={},strength_text="",elo_compare=("",0),
                direction_candidates=[]).items():
                stack.enter_context(patch.object(p,name,return_value=value))
            stack.enter_context(patch.object(p.RatingBook,"rates",return_value=rates))
            p.main()
            pair=p.load("history.json",{})["comparison"][0]
            b=p.load("board.json",{})
            item=(b["primary"]+b["board"])[0]
            self.assertNotEqual(pair["old_pick"][0],item["pick"][0])
            self.assertEqual(item["points"],p.to_points(pair["new"]))
            self.assertEqual(item["pick"],p.rank_triple(pair["new"])[:2])
            self.assertEqual(b["validation"]["live"]["dual"]["pending"],1)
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
