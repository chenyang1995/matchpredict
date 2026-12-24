"""Regression tests use synthetic teams and no network."""
import json
import unittest
from datetime import timedelta
from unittest.mock import patch
import pipeline as mp
from research_epoch import META
from official_results import when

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
        game={**META,"api_fixture_id":37,"official_match_id":"123456","kickoff":"2026-12-24 19:00","cutoff":"2026-12-24T18:55:00+08:00","match_no":"周四002","home":"A","away":"B","pick":["平"],"dual":["平","客胜"],"single":True,"sale_verified":True,"quote_at":"2026-12-24T16:00:00+08:00","sale_source_at":"2026-12-24T16:00:00+08:00","forecast_at":"2026-12-24T16:01:00+08:00","forecast_version":150,"forecast_revision":"fixture-test","locked_at":"2026-12-24T16:01:00+08:00"}
        history={**META,**{k:[game.copy()] for k in ("draws","primary","listed","sale")}}
        ledger={**META,"balance":1000,"orders":[]}
        order=dict(id="t",legs=[dict(game,pick=["主胜","平"],odds={"home":1.5,"draw":3.4})])
        broken=dict(id="broken",legs=[dict(order["legs"][0],locked_at=None)])
        mp.place_order(ledger,broken);self.assertEqual(ledger["balance"],1000)
        with patch.object(mp,"now_cst",return_value=when(game["locked_at"])):
            mp.place_order(ledger,order)
        self.assertEqual(ledger["balance"],900)
        result={**game,"issue":"2026-12-24","status":"settled","result":"平","score":"2:2","official_confirmation":True,"result_source":"https://www.sporttery.cn/jc/zqsgkj/","confirmed_at":"2026-12-24T22:00:00+08:00"}
        final=when("2026-12-24T23:00:00+08:00")
        with patch.object(mp,"api_get",side_effect=AssertionError("API-only not official")),patch.object(mp,"now_cst",return_value=final),patch("official_results.load_jc_results",return_value={}):
            self.assertEqual(mp.settle(history,ledger,"test"),0)
        self.assertEqual(ledger["balance"],900)
        with patch.object(mp,"now_cst",return_value=final),patch("official_results.load_jc_results",return_value={"37":result}):
            self.assertEqual(mp.settle(history,ledger,"test"),1)
            self.assertEqual(mp.settle(history,ledger,"test"),0)
        self.assertEqual(ledger["balance"],1070)
        settled=ledger["orders"][0]
        self.assertEqual(settled["payout"],170)
        for k in ("primary","draws","sale","listed"):
            self.assertEqual(history[k][0]["score"],"2:2")
        self.assertIsNone(a.payout(dict(settled,stake=50)))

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
