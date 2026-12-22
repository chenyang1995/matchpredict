"""Regression tests use synthetic teams and no network."""
import json
import unittest
from datetime import timedelta
from unittest.mock import patch
import pipeline as mp

import match_analysis as a


class Regression(unittest.TestCase):
    def test_line_and_goals(self):
        x=a.score_markets(1.6,1.1,-.08,-1,mp.tau)
        y=a.score_markets(1.1,1.6,-.08,"+1",mp.tau)
        self.assertEqual(x["handicap"],list(reversed(y["handicap"])))
        self.assertAlmostEqual(sum(x["totals"]),100)
        self.assertAlmostEqual(sum(x["handicap"]),100)
        self.assertGreater(x["totals"][-1],0)
        self.assertEqual(a.score_markets(1,1,0,None,mp.tau)["handicap"],[])
        self.assertGreater(a.score_markets(1,1,0,"+1",mp.tau)["handicap"][0],60)

    def test_settlement(self):
        game=dict(api_fixture_id=37,kickoff="2020-01-01 11:00",pick=["平"],dual=["平","客胜"])
        history={k:[game.copy()] for k in ("draws","primary","listed","sale")}
        fixture=dict(fixture={"id":37,"status":{"short":"AET"}},goals={"home":3,"away":2},
                     score={"fulltime":{"home":2,"away":2}})
        ledger=dict(balance=1000)
        order=dict(id="t",legs=[dict(game,pick=["主胜","平"],odds={"home":1.5,"draw":3.4})])
        mp.place_order(ledger,order)
        self.assertEqual(ledger["balance"],900)
        with patch.object(mp,"api_get",return_value={"response":[fixture]}):
            self.assertEqual(mp.settle(history,ledger,"test"),1)
            self.assertEqual(mp.settle(history,ledger,"test"),0)
        self.assertEqual(ledger["balance"],1070)
        self.assertEqual(order["payout"],170)
        for k in ("primary","draws","sale","listed"):
            self.assertEqual(history[k][0]["score"],"2:2")
        self.assertIsNone(a.payout(dict(order,stake=50)))

    def test_first_only(self):
        now=mp.now_cst()
        r=dict(api_fixture_id=99,kickoff=(now+timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"),
               pick=["平","客胜"],analysis={"draw":31})
        h={}
        a.record(h,[r],now)
        a.record(h,[dict(r,analysis={"draw":19})],now)
        self.assertEqual([x["analysis"]["draw"] for x in h["diagnostics"]],[31])
        self.assertFalse(mp.alias_hits("曼联",""))
        self.assertTrue(mp.alias_hits("法马利康","FC Famalicão"))
        self.assertTrue(mp.alias_hits("里奥阿维","Rio Ave"))

    def test_form_and_alert(self):
        f=a.form_signal([(None,1,1,1)]*4,[(None,1,1,1)]*5)
        self.assertEqual(f["pick"],"接近")
        x=a.score_markets(1.1,1.05,-.08,1,mp.tau)
        out=a.diagnostic(x,dict(pick=["主胜","平"],points={"平":28}),f,[])
        self.assertTrue(out["draw_alert"])
        self.assertIsNone(a.form_signal([],[]))
