import unittest,copy
from datetime import datetime,timedelta
import paper_combo as p
NOW=p.when("2026-12-24T12:00:00+08:00")
def fixture(n,market="had",**kw):
    prices={"had":[2.,3.8,4.],"hhad":[2.,3.8,4.],"ttg":[24.,7.,4.,3.8,5.,8.,13.,20.],"crs":[10.]*31}[market]
    leg=dict(combo=True,at=NOW.isoformat(),picks=[0],prob=[85.],prices=prices)
    if market=="hhad":leg.update(line=-1,picks=[0,1],prob=[70.,20.])
    if market=="ttg":leg.update(picks=[2,3],prob=[55.,25.])
    if market=="crs":leg.update(labels=["0:0","1:0","1:1"]+[str(i)for i in range(3,31)],picks=[0,1,2],prob=[40.,20.,10.])
    row=dict(kickoff=f"2026-12-24 {19+n%3}:30",match_no=f"周四{n:03d}",home=f"H{n}",away=f"A{n}",markets={market:leg})
    row.update(kw)
    k=p.when(row["kickoff"])-timedelta(minutes=10)
    row["research_context"]={"cutoff":k.isoformat(),"model_points":{"主胜":80,"平":12,"客胜":8},"market_points":{"主胜":65,"平":20,"客胜":15},
       "points":{"主胜":70,"平":20,"客胜":10},"analysis":{"expected":[2.2,.5],"line":-1},"research_needs":{"home":"must_win"}}
    row["research_context"]["paper_observation"]={"available":True,"input_revision":f"synthetic-{n}","forecast_at":NOW.isoformat(),"points":{"主胜":70,"平":20,"客胜":10},"analysis":{"expected":[2.2,.5],"line":-1,"handicap":[70.,20.,10.],"totals":[4,5,55,25,4,3,2,2],"scores":[[0,0,40],[1,0,20],[1,1,10]]}}
    return row
def board(rows):
    return {"sources":{"lottery":{"ok":True,"cached":False}},"mixed_fixtures":rows,
            "board":[{**r["research_context"],**{k:r[k]for k in ("kickoff","match_no","home","away")}} for r in rows]}
class TestPaper(unittest.TestCase):
    def test_cross_market_and_no_single_stake_change(self):
        rows=[fixture(i,m)for i,m in enumerate(["had","ttg","hhad","crs","had"],1)]
        r=p.report(board(rows),NOW)
        self.assertTrue(r["groups"])
        self.assertTrue(any(x["kind"]=="mixed" for x in r["groups"]))
        for g in r["groups"]:
            self.assertIn(g["size"],(2,3,4,5));self.assertEqual(len({l["fixture_id"]for l in g["legs"]}),g["size"])
            self.assertEqual(g["stake"],100);self.assertTrue(g["research_only"])
            if g["size"]==5:self.assertTrue(all(l["market"]!="crs"for l in g["legs"]))
        self.assertFalse(r["eligible"])
    def test_featured_maximum_and_no_overlapping_matches(self):
        rows=[fixture(i,("had","ttg","hhad")[i%3]) for i in range(1,10)]
        groups=p.report(board(rows),NOW)["groups"];featured=[g for g in groups if g["featured"]]
        self.assertTrue(featured);self.assertLessEqual(len(featured),4);self.assertTrue(all(g["size"]<=4 for g in featured))
        ids=[l["fixture_id"]for g in featured for l in g["legs"]]
        self.assertEqual(len(ids),len(set(ids)))
    def test_stale_and_past(self):
        b=board([fixture(1),fixture(2)])
        b["sources"]["lottery"]["cached"]=True
        self.assertEqual(p.report(b,NOW)["groups"],[])
        b=board([fixture(1),fixture(2,kickoff="2026-12-24 11:00")])
        self.assertEqual(p.report(b,NOW)["groups"],[])
    def test_no_weak_or_invalid_leg(self):
        r=fixture(1);r["research_context"]["paper_observation"]["points"]={"主胜":10,"平":45,"客胜":45}
        other=fixture(2)
        self.assertEqual(p.report(board([r,other]),NOW)["groups"],[])
        r=fixture(1);r["markets"]["had"]["combo"]=False
        self.assertEqual(p.report(board([r,other]),NOW)["groups"],[])
        r=fixture(1);r["markets"]["had"]["at"]=(NOW-timedelta(minutes=76)).isoformat()
        self.assertEqual(p.report(board([r,other]),NOW)["groups"],[])
    def test_same_fixture_and_team_excluded(self):
        a=fixture(1);b=fixture(2,home=a["home"])
        self.assertEqual(p.report(board([a,a,b]),NOW)["groups"],[])
    def test_double_high_hit_negative_excluded(self):
        a=fixture(1);a["markets"]["had"].update(prob=[60.,22.],picks=[0,1],prices=[1.5,3.2,10.])
        candidates=p.leg_candidates(a,NOW)
        self.assertFalse(any(c["width"]==2 for c in candidates))
    def test_explanatory_routes_and_no_fake_motive(self):
        result=p.leg_candidates(fixture(1),NOW)
        self.assertTrue(any(l["route"]=="A"for l in result))
        b=fixture(1,"ttg");self.assertTrue(any(l["route"]=="B"for l in p.leg_candidates(b,NOW)))
        b["research_context"]["research_needs"]={}
        self.assertTrue(all("战意" in l["route_reason"] and "未核实" in l["route_reason"] for l in p.leg_candidates(b,NOW)))
        c=fixture(1,"hhad");c["research_context"]["analysis"]["expected"]=[1.4,1.2]
        self.assertEqual(p.leg_candidates(c,NOW),[])
        a=fixture(1);a["research_context"].pop("cutoff")
        self.assertEqual(p.leg_candidates(a,NOW),[])
    def test_observation_required_and_refreshes_probabilities(self):
        a=fixture(1);b=fixture(2)
        a["research_context"]["paper_observation"]["available"]=False
        self.assertEqual(p.report(board([a,b]),NOW)["groups"],[])
        a=fixture(1)
        a["research_context"]["paper_observation"]["forecast_at"]=(NOW-timedelta(hours=2)).isoformat()
        self.assertEqual(p.report(board([a,b]),NOW)["groups"],[])
        a=fixture(1)
        a["markets"]["had"]["picks"]=[2];a["markets"]["had"]["prob"]=[90.]
        # A new research snapshot still uses its own current direction, not legacy picks.
        g=p.report(board([a,b]),NOW)["groups"]
        self.assertTrue(g)
        self.assertTrue(all(l["selections"][0]=="主胜"for x in g for l in x["legs"]))
    def test_no_cross_issue_or_unavailable_quote(self):
        a=fixture(1);b=fixture(2,kickoff="2026-12-25 20:00",match_no="周五001")
        self.assertEqual(p.report(board([a,b]),NOW)["groups"],[])
        a["markets"]["had"]["prices"][1]=None
        self.assertEqual(p.leg_candidates(a,NOW),[])
if __name__=="__main__":unittest.main()
