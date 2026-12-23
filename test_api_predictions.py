import unittest
from datetime import datetime, timedelta, timezone
from api_predictions import capture, normalize, report

NOW=datetime(2026,12,23,18,0,tzinfo=timezone(timedelta(hours=8)))
def prediction():
    return {"_status":200,"errors":[],"response":[{"predictions":{
        "percent":{"home":"45%","draw":"25%","away":"30%"},
        "under_over":"-2.5","goals":{"home":"-1.5","away":"-1.5"},
    }}]}
def row(fid, delta=1, **kwargs):
    return {"api_fixture_id":fid,"match_no":f"周三{fid:03d}","home":"Home","away":"Away",
            "kickoff":(NOW+timedelta(hours=delta)).strftime("%Y-%m-%d %H:%M"),
            "single_pick":["主胜"],"analysis":{"span":2},**kwargs}

class ApiPredictionTests(unittest.TestCase):
    def test_capture_is_deduplicated_and_prematch(self):
        history={}
        calls=[]
        def get(path,key):
            calls.append(path)
            return prediction()
        rows=[row(1),row(1),row(2,-1),row(3,30),row(4,started=True)]
        out=capture(history,rows,get,"test-key",lambda:NOW)
        self.assertEqual(out,{"attempted":1,"captured":1,"eligible":1})
        self.assertEqual(calls,["/predictions?fixture=1"])
        self.assertEqual(history["api_predictions"][0]["total_goals"],{"side":"under","value":2.5})
        self.assertNotIn("test-key",str(history))
        capture(history,rows,get,"test-key",lambda:NOW)
        self.assertEqual(len(calls),1)
        self.assertEqual(len(history["api_predictions"]),1)

    def test_response_after_kickoff_is_discarded(self):
        times=iter([NOW,NOW,NOW+timedelta(hours=1)])
        history={}
        out=capture(history,[row(1)],lambda *_:prediction(),"key",lambda:next(times))
        self.assertEqual(out["captured"],0)
        self.assertFalse(history["api_predictions"])

    def test_limit_and_errors_do_not_change_other_history(self):
        history={"listed":[{"keep":True}]}
        out=capture(history,[row(i) for i in range(1,5)],lambda *_:{"_status":429},"key",lambda:NOW)
        self.assertEqual(out["attempted"],1)
        self.assertEqual(history["listed"],[{"keep":True}])
        self.assertEqual(out["captured"],0)
        out=capture(history,[row(i) for i in range(1,5)],lambda *_:prediction(),"key",lambda:NOW,limit=2)
        self.assertEqual(out["captured"],2)
        self.assertIsNone(normalize({"_status":200,"response":[{"predictions":{"under_over":"not available"}}]}))

    def test_same_games_settlement_and_no_fake_score(self):
        history={}
        capture(history,[row(1),row(2),row(3)],lambda *_:prediction(),"key",lambda:NOW)
        history["draws"]=[{"api_fixture_id":1,"score":"1:0"},
                          {"api_fixture_id":2,"score":"1:1","void":True}]
        status=report(history)
        self.assertEqual((status["saved"],status["settled"],status["void"],status["pending"]),(3,1,1,1))
        self.assertEqual(status["direction"],{"hits":1,"count":1})
        self.assertEqual(status["local_direction_same_games"],{"hits":1,"count":1})
        self.assertEqual(status["total"],{"hits":1,"count":1})

if __name__ == "__main__":
    unittest.main()
