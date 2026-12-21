"""Offline checks for independent selection, fixture snapshots and service health."""
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import timedelta
from unittest.mock import patch
import build_search
import pipeline as mp


class SiteTests(unittest.TestCase):
    def test_season_archive_without_runner_cache(self):
        row = dict(h=1, a=2, gh=2, ga=1, t="2026-01-10T12:00:00+00:00")
        archive = {"39-2026": {"rows": [row]}}
        with TemporaryDirectory() as tmp, patch.object(mp, "DATA", Path(tmp)):
            mp.save("league_results.json", archive)
            book = mp.RatingBook("test")
            with patch.object(book, "_fetch_season", return_value=[]):
                self.assertEqual(book._rows(39, 2026, mp.now_cst())[0][:4], (1, 2, 2, 1))
            book.raw["39-2026"].update(fetched_at=1, combined_fit={"matches": 1})
            book.dirty = True
            book.save()
            self.assertEqual(mp.load("league_results.json", {}), archive)

    def test_feed_failure_on_clean_runner_retains_published_games(self):
        rows = [dict(match_no="周日001", home="A", away="B", kickoff="2030-01-06 12:00")]
        with TemporaryDirectory() as tmp, patch.object(mp, "DATA", Path(tmp)), \
                patch.object(build_search, "OUT", Path(tmp) / "match-search.json"), \
                patch.dict(os.environ, {"API_FOOTBALL_KEY":"", "SETTLE_ONLY":""}), \
                patch.object(mp, "fetch_lottery", side_effect=TimeoutError("timed out")):
            mp.save("board.json", {"primary": rows, "on_sale_count": 1})
            mp.main()
            board = mp.load("board.json", {})
            self.assertEqual(board["primary"], rows)
            self.assertEqual(board["on_sale_count"], 1)
            self.assertEqual(board["health"]["status"], "超时")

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
