import unittest
from independence_audit import quote_perturbation_test,classify_pool,roster_counts
class IndependenceAudit(unittest.TestCase):
    def test_same_nonmarket_inputs_only_official_prices_vary(self):
        s=quote_perturbation_test()
        self.assertGreater(s["legacy_max_probability_shift_pp"],0)
        self.assertAlmostEqual(s["market_removed_max_probability_shift_pp"],0)
        self.assertAlmostEqual(s["current_external_only_max_probability_shift_pp"],0)
    def test_missing_is_not_unoffered(self):
        self.assertEqual(classify_pool({}),"unknown")
        self.assertEqual(classify_pool({"roster_complete":True,"pre_kickoff_verified":True,"had_offered":False}),"unknown")
    def test_verified_categories(self):
        def r(had,hh,other):
            return dict(roster_complete=True,pre_kickoff_verified=True,had_offered=had,hhad_offered=hh,other_market_offered=other)
        self.assertEqual(roster_counts([r(True,True,False),r(False,True,False),r(False,True,True),r(False,False,True),r(False,False,False),{}]),
                         dict(had_offered=1,handicap_without_had=2,other_market_only=1,not_offered=1,unknown=1))
if __name__=="__main__":unittest.main()
