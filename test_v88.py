"""Regression tests use synthetic teams and no network."""
import json
import unittest
from datetime import timedelta
from unittest.mock import patch
import pipeline as mp
import direction_feed as feed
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
        history={k:[game.copy()] for k in ("draws","primary","listed","sale","direction")}
        history['direction']=[dict(api_fixture_id=37,kickoff=game['kickoff'],_watch=True)]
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
        for k in ("primary","draws","direction","sale","listed"):
            self.assertEqual(history[k][0]["score"],"2:2")
        self.assertIsNone(a.payout(dict(order,stake=50)))

    def test_real_prices(self):
        books=[dict(name="Other",home=1.68,draw=4.2,away=5),dict(name="Bet365",home=1.7,draw=4,away=5)]
        row=dict(api_fixture_id=1,model_points={"主胜":58,"平":25,"客胜":17},book_odds={"books":books})
        out=mp.independent_direction(row,39)
        self.assertEqual(out["source"],"Bet365")
        self.assertEqual(out["prices"],dict(主胜=1.7,平=4,客胜=5))
        self.assertIsNone(mp.independent_direction(dict(row,_harsh=True),39))
        self.assertIsNone(mp.independent_direction(dict(row,_missing={"home":[1,2,3,4,5]}),39))
        self.assertIsNone(mp.independent_direction(row,40))
        self.assertIsNone(mp.independent_direction(dict(row,book_odds={"books":books[:1]}),39))

    def test_private(self):
        h={"direction":[{"api_fixture_id":12,"home":"private row","kickoff":"2026-12-11 15:45","pick":["客胜"]}]}
        b={"direction":h["direction"],"direction_history":{}}
        l={}
        feed.emit(h,l,b)
        self.assertNotIn("private row",json.dumps([h,l,b]))
        self.assertNotIn("direction",b)
        self.assertEqual(len(l["desk"]["log"]),1)
        feed.restore(h,l)
        self.assertTrue(h["direction"][0]["_watch"])
        h["direction"][0].update(result="平",score="1:1",settled=True)
        feed.emit(h,l,b)
        feed.restore(h,l)
        self.assertTrue(h["direction"][0]["settled"])
        feed.emit(h,l,b)
        self.assertEqual(len(l["desk"]["log"]),2)

    def test_observation_limit(self):
        now=mp.now_cst()
        games=[dict(api_fixture_id=i,kickoff=(now-timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M")) for i in range(10)]
        calls=[]
        def get(path,key):
            calls.append(path)
            return {}
        self.assertEqual(feed.observe(games,"test",now,get),[])
        self.assertEqual(len(calls),4)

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
