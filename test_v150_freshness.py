import unittest
from datetime import datetime,timedelta
from unittest.mock import patch
from sale_fresh import fresh_sale,forecast_ready,valid_lock,verified_open_rows,lock_meta
from research_epoch import META
import pipeline as p

NOW=datetime.fromisoformat("2026-12-24T16:00:00+08:00")
def base():
    return dict(home="A",away="B",match_no="周四001",kickoff="2026-12-24 19:30",cutoff="2026-12-24 19:00")
def offer():
    return dict(base(),match_id="1",source_at=NOW.isoformat(),pool_selling=True,pool_combo=True,pool_single=True,had={"h":2,"d":3,"a":4})
def source():
    return dict(ok=True,cached=False,fetched_at=NOW.isoformat())
class Freshness(unittest.TestCase):
    def test_exact_current_official_sale_and_freshness(self):
        rows,pools=verified_open_rows([base()],{"had":[offer()]},source(),NOW)
        self.assertEqual(len(rows),1)
        row=rows[0];self.assertTrue(fresh_sale(row,NOW))
        self.assertFalse(fresh_sale(row,NOW+timedelta(minutes=16)))
        self.assertFalse(fresh_sale(dict(row,cutoff=""),NOW))
        self.assertFalse(fresh_sale(dict(row,cutoff="2026-12-24 16:00"),NOW))
        self.assertFalse(forecast_ready(row,NOW))
        row.update(forecast_version=150,forecast_revision="r1",forecast_at=NOW.isoformat(),api_fixture_id=123)
        self.assertTrue(valid_lock(lock_meta(row,NOW)))
        self.assertEqual(lock_meta(row,NOW+timedelta(hours=3)),{})
        for bad_source in [dict(source(),cached=True),dict(source(),ok=False),dict(source(),fetched_at="2026-12-24T15:00:00+08:00")]:
            self.assertEqual(verified_open_rows([base()],{"had":[offer()]},bad_source,NOW)[0],[])
        for bad in [dict(offer(),pool_selling=False),dict(offer(),home="C"),dict(offer(),source_at="2026-12-24T15:00:00+08:00")]:
            self.assertEqual(verified_open_rows([base()],{"had":[bad]},source(),NOW)[0],[])
        self.assertEqual(verified_open_rows([base()],{"had":[offer(),offer()]},source(),NOW)[0],[])
    def test_first_quote_not_stable_and_actual_movement(self):
        first={"home":2,"ts":"2026-12-24T15:30:00+08:00"}
        self.assertIn("未核实",p.move_label("home",{k:first for k in ("current","opening","previous")})[0])
        last={"home":2,"ts":NOW.isoformat()}
        self.assertIn("未核实",p.move_label("home",dict(current=last,opening=first,previous=first))[0])
        previous={"home":2,"ts":"2026-12-24T15:45:00+08:00"}
        self.assertIn("稳定已核实",p.move_label("home",dict(current=last,opening=first,previous=previous))[0])
        self.assertTrue(p.move_label("home",dict(current=dict(last,home=2.25),opening=first,previous=first))[1])
        self.assertIn("高危降水",p.move_label("home",dict(current=dict(last,home=1.6),opening=first,previous=previous))[0])
        self.assertTrue(p.move_label("home",dict(current=dict(last,home=1.6),opening=first,previous=previous))[1])
    def test_no_duplicate_paper_ticket(self):
        row=verified_open_rows([base()],{"had":[offer()]},source(),NOW)[0][0]
        row.update(forecast_at=NOW.isoformat(),forecast_version=150,forecast_revision="r",api_fixture_id=123,pick=["主胜"])
        with patch.object(p,"now_cst",return_value=NOW):
            leg=p.leg_from(row)
            ledger=dict(balance=1000,orders=[])
            p.place_order(ledger,dict(id="x",legs=[leg]))
            p.place_order(ledger,dict(id="y",legs=[leg]))
            p.place_order(ledger,dict(id="z",legs=[dict(leg,locked_at=None)]))
            self.assertEqual(len(ledger["orders"]),1)
            self.assertEqual(ledger["balance"],1000-p.STAKE)
