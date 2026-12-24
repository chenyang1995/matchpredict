"""Offline checks for independent selection, fixture snapshots and service health."""
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import timedelta
from unittest.mock import patch
import build_search
import pipeline as mp
from research_epoch import META
from official_results import when


class SiteTests(unittest.TestCase):
    def test_portugal_fixture_names(self):
        for name, api in [("布拉加", "SC Braga"), ("维塞乌", "Academico Viseu"),
                          ("里斯本", "Sporting CP"), ("埃斯托里", "Estoril")]:
            self.assertTrue(mp.alias_hits(name, api), name)
        self.assertFalse(mp.alias_hits("里斯本", "Benfica"))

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

    def test_feed_failure_on_clean_runner_does_not_carry_active_games(self):
        rows = [dict(match_no="周日001", home="A", away="B", kickoff="2030-01-06 12:00")]
        with TemporaryDirectory() as tmp, patch.object(mp, "DATA", Path(tmp)), \
                patch.object(build_search, "OUT", Path(tmp) / "match-search.json"), \
                patch.dict(os.environ, {"API_FOOTBALL_KEY":"", "SETTLE_ONLY":"", "MATCHPREDICT_PUBLIC_DATA_AUTHORIZED":"true"}), \
                patch.object(mp.goals, "fetch_pools", return_value={}), patch.object(mp, "fetch_lottery", side_effect=TimeoutError("timed out")):
            mp.save("history.json", {**META,"draws":[],"primary":[],"secondary":[],"parlays":[]})
            mp.save("ledger.json", {**META,"initial":1000,"balance":1000,"invested":0,"payout":0,"orders":[]})
            mp.save("board.json", {**META,"primary": rows, "on_sale_count": 1})
            mp.main()
            board = mp.load("board.json", {})
            self.assertEqual(board["primary"], [])
            self.assertEqual(board["on_sale_count"], 0)
            self.assertEqual(board["health"]["status"], "超时")

    def test_health(self):
        for message, state in (("HTTP 429","限流"),("timed out","超时"),("HTTP 500","异常")):
            board = {"beijing_now":"2026-12-19 18:00"}
            mp.update_health(board, {"health":{"last_success":"2026-12-19 17:00"}}, 0,
                             {"results":{"ok":False,"message":message}})
            self.assertEqual(board["health"]["status"],state)
            self.assertEqual(board["health"]["last_success"],"2026-12-19 17:00")

    def test_results_without_prediction(self):
        row = dict(kickoff="2026-12-24 19:00",cutoff="2026-12-24 18:55",match_no="周四001",api_fixture_id=7,home="A",away="B")
        history = {**META,"draws":[dict(row)]}
        result={**row,"issue":"2026-12-24","status":"settled","result":"平","score":"2:2","half":"0:1","official_confirmation":True,"result_source":"https://www.sporttery.cn/jc/zqsgkj/","confirmed_at":"2026-12-24T22:00:00+08:00"}
        now=when("2026-12-24T23:00:00+08:00")
        with patch.object(mp,"api_get",side_effect=AssertionError("secondary provider is not settlement")),patch.object(mp,"now_cst",return_value=now),patch("official_results.load_jc_results",return_value={}):
            self.assertEqual(mp.settle(history,{}, "mock"),0)
            self.assertNotIn("result",history["draws"][0])
        with patch.object(mp,"now_cst",return_value=now),patch("official_results.load_jc_results",return_value={"7":result}):
            self.assertEqual(mp.settle(history, {}, "mock"),1)
            self.assertEqual(mp.settle(history, {}, "mock"),0)
        self.assertEqual(len(history["draws"]),1)
        self.assertEqual(history["draws"][0]["result"],"平")
        self.assertEqual(history["draws"][0]["half"],"0:1")
        self.assertTrue(history["draws"][0]["official_confirmation"])
        self.assertFalse(history.get("sale"))


if __name__ == "__main__":
    unittest.main()
