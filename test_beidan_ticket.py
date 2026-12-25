import unittest
from beidan_ticket import calc_ticket, judge, winning_sps

class Ticket(unittest.TestCase):
    def test_five_plays_and_handicap_sign(self):
        self.assertEqual(judge("handicap", 3, 2, -1), "1")
        self.assertEqual(judge("score", 5, 1), "胜其它")
        self.assertEqual(judge("goals", 4, 3), "7+")
        self.assertEqual(judge("half_full", 2, 1, 0, half=(1, 0)), "3-3")
        self.assertEqual(judge("odd_even", 2, 1), "上单")

    def test_void_leg_is_sp_one_and_miss_drops(self):
        bets = [
            {"play": "handicap", "line": 0, "selections": {"3": "2.2", "1": "3.1", "0": "2.8"}},
            {"play": "handicap", "line": 0, "selections": {"3": "1.9"}},
        ]
        results = [
            {"valid": True, "h": 2, "a": 1, "half_h": 1, "half_a": 0},
            {"valid": False, "h": 0, "a": 0},
        ]
        ticket = calc_ticket(bets, results, 2, 2)
        self.assertEqual(ticket["details"][0]["sp"], ["2.2", "1"])
        self.assertEqual(ticket["pre_tax"], 2.86)
        self.assertEqual(ticket["cost"], 6.0)
        miss_bets = [{"play": "handicap", "line": 0, "selections": {"3": "2.2"}}, bets[1]]
        miss = calc_ticket(miss_bets, [{"valid": True, "h": 0, "a": 1}, results[1]], 2, 2)
        self.assertEqual(miss["details"], [])
        self.assertEqual(miss["pre_tax"], 0)

    def test_free_pass_and_multiple_use_draw_sp_only(self):
        bets = [
            {"play": "goals", "selections": {"2": "3.0", "3": "4.0"}},
            {"play": "score", "selections": {"1:0": "6.0"}},
            {"play": "handicap", "line": 0, "selections": {"3": "2.0"}},
        ]
        results = [
            {"valid": True, "h": 1, "a": 1},
            {"valid": True, "h": 1, "a": 0},
            {"valid": True, "h": 2, "a": 0},
        ]
        ticket = calc_ticket(bets, results, 2, 3, multiple=2)
        self.assertTrue(ticket["details"])
        self.assertEqual(ticket["cost"], 28.0)
        self.assertGreater(ticket["pre_tax"], 0)
        self.assertEqual(winning_sps(bets[0], results[0]), [__import__("decimal").Decimal("3.0")])

    def test_paper_portfolio_keeps_equal_split_and_void_sp_one(self):
        from beidan_ticket import paper_settle
        self.assertEqual(paper_settle([(True, "3.0", 1, False)], units=1)["return"], 195.0)
        self.assertEqual(paper_settle([(True, "3.0", 1, False)], units=2)["return"], 97.5)
        self.assertEqual(paper_settle([(True, "5", 1, False), (True, "1", 2, True)], units=2)["return"], 325.0)
        self.assertEqual(paper_settle([(True, "1", 1, True), (True, "1", 1, True)])["status"], "void")
        self.assertEqual(paper_settle([(False, "3.0", 1, False)])["return"], 0.0)
