"""Exact small-slate checks for the mixed simulation."""
from collections import defaultdict
from datetime import datetime
from itertools import combinations, product
import unittest

import mixed_replay as replay


class MixedReplayTests(unittest.TestCase):
    def test_all_scope_and_play_combinations(self):
        now = datetime.fromisoformat("2026-12-22T13:00:00+08:00")
        markets = {
            "had": dict(prices=[2,3,4],picks=[0,1],prob=[46,28],single=True,combo=True,line=None),
            "hhad": dict(prices=[3,4,2],picks=[2,1],prob=[52,28],single=True,combo=True,line=-1),
            "ttg": dict(prices=[16,6,3.2,3.6,5,8,12,17],picks=[2,3],prob=[32,25],single=True,combo=True,line=None),
        }
        rows = [dict(kickoff=f"2026-12-22 2{i}:00",match_no=f"周二00{i+1}",day="2026-12-22",
                     home=f"H{i}",away=f"A{i}",markets=markets) for i in range(4)]
        scores=[(1,1),(2,1),(2,0),None]
        history = dict(mixed_replay=[dict(r,scope="open") for r in rows]+
                                    [dict(r,scope="listed") for r in rows[:2]],
                       draws=[dict(r,score=f"{score[0]}:{score[1]}") for r,score in zip(rows,scores) if score])
        report=replay.summarize(history,now)
        self.assertEqual((report["open"]["fixtures"],report["listed"]["fixtures"]),(0,0))
        self.assertEqual(report["open"]["entries"],[])
        for scope, games in [("open",rows),("listed",rows[:2])]:
            expected=defaultdict(lambda:[0,0,0,0.])
            for width,size in product((1,2),(1,2,3,4)):
                for group in combinations(games,size):
                    for variants in product(markets,repeat=size):
                        key=(size,tuple(x for x in replay.MARKETS if x in variants),width)
                        slot=expected[key]
                        slot[0]+=1
                        factors=[replay.leg_return(m,markets[m],scores[rows.index(r)],width)
                                 for r,m in zip(group,variants)]
                        if None not in factors:
                            slot[1]+=1
                            slot[2]+=all(factors)
                            gross=100
                            for v in factors:
                                gross*=v
                            slot[3]+=gross
            for width in (1,2):
                actual=defaultdict(replay.counters)
                replay.apply_day(games,{replay.key(r):scores[rows.index(r)] for r in games},width,actual)
                for (size,mask),values in actual.items():
                    key=(size,tuple(m for i,m in enumerate(replay.MARKETS) if mask&(1<<i)),width)
                    if key not in expected:continue
                    count,done,hit,gross=expected[key]
                    self.assertEqual(values[:3],[count,done,hit])
                    self.assertAlmostEqual(values[3]*100,gross,places=2)
        recs=list(replay.recommendations(rows))
        self.assertEqual(len(recs),6)
        for rec in recs:
            self.assertEqual(len({replay.key(r) for r in rec["legs"]}),rec["size"])
            self.assertGreaterEqual(len({r["market"] for r in rec["legs"]}),2)

    def test_five_leg_recommendations_respect_score_limit(self):
        def market(p):
            return dict(combo=True,prob=[p],prices=[2],picks=[0],line=None)
        rows=[dict(kickoff="2026-12-22 20:00",match_no=f"周二00{i}",home=f"H{i}",away=f"A{i}",
                   markets=dict(had=market(45),ttg=market(35),crs=market(60))) for i in range(5)]
        recs={r["size"]:{l["market"] for l in r["legs"]} for r in replay.recommendations(rows)}
        self.assertIn("crs",recs[4])
        self.assertEqual(recs[5],{"had","ttg"})

    def test_warning_and_score(self):
        now=datetime.fromisoformat("2026-12-22T10:00:00+08:00")
        crs=dict(labels=["1:0","2:1","1:1"],prices=[6,10,12],picks=[0,1,2],prob=[11,10,9],combo=True,single=True)
        ttg=dict(prices=[5]*8,picks=[2,3],prob=[25,24],combo=True,single=True)
        r=dict(warn=True)
        replay.lock_switch(r,dict(crs=crs,ttg=ttg),now)
        self.assertEqual(r["switches"]["single"]["autoAlt"]["market"],"ttg")
        self.assertEqual(replay.leg_return("crs",crs,(1,1),3),4)
        self.assertEqual(replay.leg_return("crs",crs,(1,1),2),0)
        replay.lock_switch(r,dict(crs=crs),now)
        self.assertEqual(r["switches"]["combo"]["autoAlt"]["market"],"ttg")

    def test_holdout_and_ticket_counts(self):
        from datetime import timedelta
        history=dict(draws=[],mixed_replay=[])
        for i in range(200):
            day=(datetime(2026,1,1)+timedelta(days=i//5)).date().isoformat()
            had=dict(single=True,combo=True,prices=[1.6,3,4],picks=[0,1])
            row=dict(match_no=str(i),home="a",away="b",day=day,kickoff=day+" 20:00",
                     at=day+"T12:00",scope="open",markets=dict(had=had))
            history["mixed_replay"].extend([row,row])
            history["draws"].append(dict(row,score="1:0" if i<100 else "0:0"))
        # Old untimestamped/reconstructed results are no longer evidence.
        report=replay.summarize(history,datetime.fromisoformat("2026-12-24T18:00:00+08:00"))
        self.assertEqual(report["long_term"],{})
        self.assertEqual(replay.result_index(history),{})
        self.assertEqual(report["open"]["entries"],[])
        row["at"]=row["kickoff"]
        self.assertFalse(replay.long_day([row],{replay.key(row):(1,0)},{}))

    def test_imported_interval_and_duplicate(self):
        now=datetime.fromisoformat("2026-12-22T23:00:00+08:00")
        r=dict(home="H",away="A",kickoff="2026-12-22 20:00",match_no="周二001",day="2026-12-22",
               at="2026-12-22 13:00",scope="open",imported=True,
               markets=dict(ttg=dict(picks=[2,3],min_width=2,prices=[4]*8,single=True,combo=True)))
        draw=dict(r,score="1:1",result="平",archived=True,odds=dict(home=2,draw=3,away=4),odds_at=r["at"])
        h=dict(draws=[draw,draw],sale=[dict(r,single="主胜",dual=["主胜","平"])],mixed_replay=[r,r])
        report=replay.summarize(h,now)
        self.assertEqual(report,replay.summarize(h,now))
        self.assertEqual(report["open"]["entries"],[])
        self.assertEqual(report["open"]["fixtures"],0)
        self.assertEqual(report["long_term"],{})
        self.assertEqual(report["open"]["accounts"],{})
