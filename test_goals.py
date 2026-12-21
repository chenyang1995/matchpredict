import unittest
from unittest.mock import patch
import goals
import pipeline as p
import comparison


class Cases(unittest.TestCase):
    def test_budget(self):
        p.reset_budget()
        self.addCleanup(p.reset_budget)
        with patch.object(p,"http_get",return_value=(200,{"X-Ratelimit-Requests-Remaining":"340"},b'{"response":[]}')) as req:
            p.api_get("/fixtures","test")
            p.api_get("/fixtures","test")
            self.assertEqual(429,p.api_get("/odds","test")["_status"])
            self.assertEqual(200,p.api_get("/fixtures?ids=1","test",settlement=True)["_status"])
            self.assertEqual(req.call_count,2)
            p._api.update(remaining=7500,spent=180)
            self.assertEqual(429,p.api_get("/new","test")["_status"])

    def test_all_goals(self):
        row=dict(kickoff="2026-12-22 01:00",match_no="周一001",qualified=False)
        odds={f"s{i}":i+3 for i in range(8)}
        results=goals.build([row],[dict(row,ttg=odds),dict(row,match_no="周一002",ttg=odds)])
        self.assertEqual(len(results),2)
        self.assertAlmostEqual(sum(results[0]["estimate"]["totals"]),100)
        self.assertIsNone(goals.market_totals({"s0":2}))

    def test_actual_performance(self):
        h={"form":.8,"xg":2,"lost":.32}
        a={"form":.2,"xg":1}
        self.assertEqual(comparison.performance([h,a])["pick"],"需复核")
        self.assertEqual(comparison.performance([{},{}])["pick"],"资料不足")
