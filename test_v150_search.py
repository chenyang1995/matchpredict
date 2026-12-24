import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import build_search as search
from research_epoch import META,EPOCH_AT


def lock(**kwargs):
    return {**META, "sale_verified":True, "official_match_id":"o1", "api_fixture_id":1,
        "match_no":"周四001","home":"H","away":"A","kickoff":"2026-12-24T17:00:00+08:00",
        "cutoff":"2026-12-24T16:55:00+08:00","quote_at":"2026-12-24T15:00:00+08:00",
        "sale_source_at":"2026-12-24T15:00:00+08:00","forecast_at":"2026-12-24T15:01:00+08:00",
        "locked_at":"2026-12-24T15:02:00+08:00","forecast_version":150,"forecast_revision":"r1",
        "pick":["主胜"],"dual":["主胜","平"],**kwargs}


class SearchEpochTests(unittest.TestCase):
    def test_untrusted_search_and_archived_current_board_never_reintroduced(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(search,"OUT",Path(folder)/"derived.json"):
            search.OUT.write_text(json.dumps([lock()]))
            h={**META,"search":[lock()],"sale":[lock(locked_at="2026-12-24T18:00:00+08:00")]}
            board={**META,"primary":[lock()]}
            self.assertEqual(search.record_current(board,h),[])
            self.assertEqual(json.loads(search.OUT.read_text()),[])
            self.assertEqual(search.record_current({}, {**META,"sale":[lock()]}),[])
    def test_valid_unique_lock_and_official_result_identity(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(search,"OUT",Path(folder)/"derived.json"):
            h={**META,"primary":[lock()],"sale":[lock()],"draws":[lock(official_confirmation=True,home="other",result="主胜",score="1:0"),lock(official_confirmation=False,result="主胜",score="1:0")]}
            rows=search.record_current(META,h)
            self.assertEqual(len(rows),1)
            self.assertTrue(rows[0]["listed"])
            self.assertEqual(rows[0]["result"],"")
            h["draws"].append(lock(official_confirmation=True,result="平",score="1:1"))
            self.assertEqual(search.record_current(META,h)[0]["score"],"1:1")
    def test_mismatched_fixture_id_and_bad_epoch_blocked(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(search,"OUT",Path(folder)/"derived.json"):
            h={**META,"sale":[lock(), lock(official_match_id="o2",research_epoch="old")],"draws":[lock(official_confirmation=True,api_fixture_id=99,result="平")]}
            rows=search.record_current(META,h)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["result"],"")
