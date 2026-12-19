"""Offline checks for independent selection, fixture snapshots and service health."""
import unittest
from datetime import timedelta
from unittest.mock import patch
import pipeline as mp


class SiteTests(unittest.TestCase):
    def test_directions(self):
        now = mp.now_cst()
        rows = [dict(api_fixture_id=i, kickoff=(now+timedelta(hours=2)).strftime("%Y-%m-%d %H:%M"),
                     single_pick=["主胜"], pick=["主胜","平"], confidence=60+i) for i in range(1,21)]
        history = {}
        self.assertEqual(len(mp.select_directions(history, rows, now)), 15)
        self.assertEqual(history["direction"][0]["api_fixture_id"], 20)
        self.assertFalse(mp.select_directions(history, rows, now))
        self.assertTrue({98,292}.issubset(mp.DIRECTION_LEAGUES))
        self.assertFalse({40,99,141}.intersection(mp.DIRECTION_LEAGUES))

    def test_health(self):
        for message, state in (("HTTP 429","限流"),("timed out","超时"),("HTTP 500","异常")):
            board = {"beijing_now":"2026-12-19 18:00"}
            mp.update_health(board, {"health":{"last_success":"2026-12-19 17:00"}}, 0,
                             {"results":{"ok":False,"message":message}})
            self.assertEqual(board["health"]["status"],state)
            self.assertEqual(board["health"]["last_success"],"2026-12-19 17:00")

    def test_results_without_prediction(self):
        row = dict(kickoff="2020-01-01 00:00",match_no="周二001",api_fixture_id=7)
        history = {"search":[row, row]}
        item = dict(fixture={"id":7,"status":{"short":"AET"}},goals={"home":3,"away":2},
                    score={"fulltime":{"home":2,"away":2},"halftime":{"home":0,"away":1}})
        with patch.object(mp,"api_get",return_value={"response":[item]}):
            self.assertEqual(mp.settle(history, {}, "mock"),1)
            self.assertEqual(mp.settle(history, {}, "mock"),0)
        self.assertEqual(len(history["draws"]),1)
        self.assertEqual(history["draws"][0]["result"],"平")
        self.assertEqual(history["draws"][0]["half"],"0:1")
        self.assertFalse(history.get("sale"))


if __name__ == "__main__":
    unittest.main()
