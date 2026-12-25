import json
import unittest
from pathlib import Path
from quote_snapshot_display import generate

class DisplaySnapshotTest(unittest.TestCase):
    def test_existing_public_artifact(self):
        data=json.loads(Path("data/market_reference.json").read_text())
        self.assertEqual(data["schema"],"market-reference-v1")
        self.assertEqual(len(data["rows"]),6)
        self.assertEqual([r["match_no"] for r in data["rows"] if r["reference"]["rank"]],["周六005","周六007","周六016","周六017"])
        for row in data["rows"]:
            self.assertNotIn("confidence",row)
            self.assertNotIn("forecast_version",row)
            self.assertNotIn("sale_verified",row)
            self.assertIn("price_comparison",row["reference"])
            self.assertNotEqual(row["reference"]["price_comparison"]["overround_gap_pp"],row["reference"]["max_gap_pp"])
    def test_unverified_source_rejected(self):
        with self.assertRaises(ValueError):
            generate({"source_verified":False},{})
    def test_formal_forecast_not_faked(self):
        with self.assertRaises(ValueError):
            generate({"source_verified":True,"eligible_for_forecast":True},{})
