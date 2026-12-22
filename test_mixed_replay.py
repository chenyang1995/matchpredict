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
        self.assertEqual((report["open"]["fixtures"],report["listed"]["fixtures"]),(4,2))
        for scope, games in [("open",rows),("listed",rows[:2])]:
            expected=defaultdict(lambda:[0,0,0,0.])
            for width,size in product((1,2),(1,2,3,4)):
                for group in combinations(games,size):
                    for variants in product(replay.MARKETS,repeat=size):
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
            entries=report[scope]["entries"]
            self.assertEqual(len(entries),len(expected))
            for entry in entries:
                key=(entry["size"],tuple(entry["markets"]),entry["width"])
                count,done,hit,gross=expected[key]
                self.assertEqual([entry["count"],entry["done"],entry["hit"]],[count,done,hit])
                self.assertAlmostEqual(entry["gross"],round(gross,2),places=2)
        recs=list(replay.recommendations(rows))
        self.assertEqual(len(recs),6)
        for rec in recs:
            self.assertEqual(len({replay.key(r) for r in rec["legs"]}),rec["size"])
            self.assertGreaterEqual(len({r["market"] for r in rec["legs"]}),2)
