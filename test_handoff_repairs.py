import unittest
from unittest.mock import patch
import pipeline, comparison, beidan_ticket
class HandoffRepairs(unittest.TestCase):
    def test_all_qualified_without_fixed_slots(self):
        rows=[{"qualified":True,"confidence":50+i} for i in range(19)]+[{"qualified":False,"confidence":99}]
        with patch.object(pipeline,"forecast_ready",return_value=True):
            out=pipeline.rank_qualified(rows,None)
            self.assertEqual(len(out),19)
            self.assertEqual([r["confidence"] for r in out],list(range(68,49,-1)))
    def test_external_only_and_missing_market(self):
        base=[.4,.3,.3]; profiles=[{},{}]
        row={"odds":{"home":1.1,"draw":3.5,"away":9}}
        a=comparison.forecast(base,row,profiles)
        self.assertIn("市场",a["missing"])
        row["odds"]["home"]=9
        self.assertEqual(comparison.forecast(base,row,profiles)["prob"],a["prob"])
        row["book_odds"]={"books":[{"home":1.5,"draw":4,"away":5},{"home":1.6,"draw":3.8,"away":5.2}]}
        b=comparison.forecast(base,row,profiles)
        self.assertNotIn("市场",b["missing"])
        self.assertNotEqual(b["prob"],a["prob"])
        self.assertAlmostEqual(sum(b["prob"]),1)
    def test_missing_beidan_result_not_void(self):
        with self.assertRaises(ValueError):beidan_ticket.winning_sps({},None)
if __name__=="__main__":unittest.main()
