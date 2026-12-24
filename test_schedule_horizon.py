import unittest,json
from datetime import datetime
from unittest.mock import patch
import schedule_horizon as h
import goals
from research_epoch import META

class HorizonTest(unittest.TestCase):
 def setUp(self):
  self.now=datetime.fromisoformat("2026-12-24T17:00:00+08:00")
  self.r={"matchNumStr":"周六001","matchId":123,"matchDate":"2026-12-27","matchTime":"01:00:00","homeTeamAbbName":"A","awayTeamAbbName":"B","leagueAbbName":"League","matchStatus":"NotSelling","isHide":False,"had":{"h":"2.2"}}
 def doc(self,*rs):return {"success":True,"value":{"matchInfoList":[{"subMatchList":list(rs)}]}}
 def test_cross_midnight_and_no_odds(self):
  rows=h.schedule_rows(self.doc(self.r),self.now.isoformat(),self.now,goals.URL.replace("=ttg","=had"))
  self.assertEqual(rows[0]["issue_date"],"2026-12-26")
  self.assertEqual(rows[0]["kickoff"],"2026-12-27 01:00")
  self.assertNotIn("odds",rows[0]);self.assertNotIn("had",rows[0]);self.assertNotIn("forecast_version",rows[0]);self.assertNotIn("sale_verified",rows[0])
 def test_window_terminal_hidden_duplicate(self):
  good=self.r
  d6={**good,"matchId":2,"matchNumStr":"周三002","matchDate":"2026-12-30"}
  bad={**good,"matchId":3,"matchStatus":"Finished"}
  hide={**good,"matchId":4,"isHide":True}
  duplicate={**good}
  self.assertEqual(h.schedule_rows(self.doc(good,d6,bad,hide,duplicate),self.now.isoformat(),self.now,"source"),[])
 def test_existing_pools_do_not_admit_unsold(self):
  scheduled=self.r;selling={**self.r,"matchId":124,"matchNumStr":"周六002","matchStatus":"Selling","poolList":[{"poolCode":"HAD","poolStatus":"Selling"}]}
  self.assertEqual([r["match_id"] for r in goals.fixtures(self.doc(scheduled,selling),"had")],[124])
  self.assertEqual(len(h.schedule_rows(self.doc(scheduled,selling),self.now.isoformat(),self.now,"source")),2)
