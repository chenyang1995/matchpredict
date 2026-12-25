from datetime import datetime,timedelta
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET
import json, unittest
import beidan as b

NOW=datetime(2026,12,24,16,22,tzinfo=b.CST)
FINAL=NOW+timedelta(hours=4)
def source(issue,game,state="销售中",score="",half="",values=None,line=-1,cutoff=None,drawed=False):
    k=b.MARKETS[game];opts=b.OPTIONS[k];cutoff=cutoff or b.stamp(NOW+timedelta(hours=3))
    r=ET.Element("info");ET.SubElement(r,"code").text="0";g=ET.SubElement(r,"gameinfos")
    ET.SubElement(g,"id").text=str(game);d=ET.SubElement(g,"thisDraw");ET.SubElement(d,"no").text=issue
    names=ET.SubElement(g,"selectionNames")
    for opt in opts:ET.SubElement(names,"item").text=opt
    matches=ET.SubElement(r,"matches");m=ET.SubElement(matches,"matchInfo")
    ET.SubElement(m,"matchTime",time="2026-12-24")
    elem=ET.SubElement(m,"matchelem");x=ET.SubElement(elem,"item",no="1")
    fields={"no":"1","matchupUniqueNo":issue+"-0001-test","host":"主","guest":"客","leagueName":"测试联赛","gameTypeName":"足球","endTime":cutoff,"drawed":str(drawed),"handicap":str(line if game==200 else 0),"soccer":score,"halfsoccer":half,"matchandstate":state,"matchstopstate":state}
    for name,val in fields.items():ET.SubElement(x,name).text=val
    sp=ET.SubElement(x,"spitem")
    for i,k in enumerate(opts,1):ET.SubElement(sp,f"sp{i}_v").text=str((values or {}).get(k,3 if not drawed else 0))
    return ET.tostring(r)

def confirmed(fid, market, winning=None, draw_sp=None, status="settled"):
    issue="26128"; cutoff=b.stamp(NOW+timedelta(hours=3))
    return {"id":fid,"issue":issue,"cutoff":cutoff,"markets":{market:{"fixture_id":fid,"issue":issue,"market":market,"official_confirmation":True,"source":b.xml_url(issue,next(g for g,m in b.MARKETS.items() if m==market)),"confirmed_at":b.stamp(FINAL),"status":status,"winning":winning,"draw_sp":draw_sp}}}
def locked(fid, market, picks):
    return {"id":fid,"market":market,"picks":picks,"issue":"26128","cutoff":b.stamp(NOW+timedelta(hours=3)),"locked_at":b.stamp(NOW),"sp_observed_at":b.stamp(NOW),"preclose_sp":{k:"3.0" for k in picks}}

class TestNorth(unittest.TestCase):
    def test_25_score_buckets_and_handicap(self):
        self.assertEqual(len(b.SCORES),25)
        self.assertEqual(b.score_category(1,5),"负其它")
        self.assertEqual(b.result_for("handicap",(3,2),-1),"1")
        self.assertEqual(b.result_for("goals",(5,3),-2),"7+")
    def test_official_sign_requires_result_and_award(self):
        r=next(iter(b.parse_market(source("26128",200,"已开奖","3:2","1:0",{"1":-3.021934},drawed=True),"26128",200,FINAL).values()))
        self.assertEqual(r["market"]["status"],"settled");self.assertEqual(r["market"]["draw_sp"],"3.021934")
        bad=next(iter(b.parse_market(source("26128",200,"已停售","3:2","1:0",{"1":-3},drawed=False),"26128",200,FINAL).values()))
        self.assertEqual(bad["market"]["status"],"pending")
    def test_exact_all_sp_ones_void(self):
        r=next(iter(b.parse_market(source("26128",200,"已开奖",values={x:-1 for x in b.OPTIONS["handicap"]},drawed=True),"26128",200,FINAL).values()))
        self.assertEqual(r["status"],"void")
    def test_freeze_only_selling_future_and_no_backfill(self):
        sources={g:source("26128",g) for g in b.MARKETS}
        board,h,l=b.update({"26128":sources},["26128"],NOW)
        self.assertEqual(board["prediction_count"],1)
        p=next(iter(h["predictions"].values()));self.assertEqual(p["markets"]["handicap"]["kind"],"market_baseline")
        changed={g:source("26128",g,values={x:5 for x in b.OPTIONS[b.MARKETS[g]]}) for g in b.MARKETS}
        _,h2,_=b.update({"26128":changed},["26128"],NOW+timedelta(minutes=1),h)
        self.assertEqual(next(iter(h2["predictions"].values())),p)
        expired={g:source("26129",g,cutoff=b.stamp(NOW-timedelta(minutes=1))) for g in b.MARKETS}
        board,h,_=b.update({"26129":expired},["26129"],NOW)
        self.assertEqual(board["prediction_count"],0)
    def test_market_sp_only_after_settlement_paper(self):
        fixture={"a":confirmed("a","handicap","1","3.0")}
        leg=[locked("a","handicap",["1"])]
        self.assertEqual(b.evaluate(leg,fixture,FINAL)["return"],195)
        fixture["a"]=confirmed("a","handicap","1","1.2")
        self.assertEqual(b.evaluate([locked("a","handicap",["1"])],fixture,FINAL)["return"],78)
        fixture["a"]=confirmed("a","handicap","1","3.0")
        leg=[locked("a","handicap",["3","1"])]
        self.assertEqual(b.evaluate(leg,fixture,FINAL)["return"],97.5)
        fixture["a"]["markets"]["handicap"]={"status":"pending","ref_sp":{"1":4}}
        self.assertIsNone(b.evaluate(leg,fixture,FINAL))
        fixture["a"]=confirmed("a","handicap",status="void")
        self.assertEqual(b.evaluate(leg,fixture,FINAL)["status"],"void")
    def test_live_snapshot_isolated_no_fake_history(self):
        h=json.loads((b.DATA/"history.json").read_text());board=json.loads((b.DATA/"board.json").read_text())
        self.assertEqual(board["all_count"],len(h["fixtures"]))
        self.assertTrue(all(r["id"].startswith(r["issue"]+"-") for r in h["fixtures"].values()))
        for p in h["predictions"].values():self.assertLess(b.dt(p["captured_at"]),b.dt(p["cutoff"]))
        self.assertEqual(json.loads((b.DATA/"ledger.json").read_text())["type"],"beidan-paper-only")
    def test_source_error_does_not_reset_historical_record(self):
        sources={g:source("26128",g) for g in b.MARKETS}
        _,h,_=b.update({"26128":sources},["26128"],NOW)
        board,old,l=b.update({},["26129"],NOW,h)
        self.assertTrue(board["has_errors"]);self.assertEqual(len(old["fixtures"]),1)
    def test_no_predictions_when_market_source_incomplete(self):
        sources={g:source("26128",g) for g in b.MARKETS if g!=250}
        board,h,_=b.update({"26128":sources},["26128"],NOW)
        self.assertTrue(board["has_errors"])
        self.assertEqual(board["prediction_count"],0)
        self.assertEqual(len(h["fixtures"]),1)
    def test_combo_void_is_sp_one_and_all_void_excluded(self):
        fixtures={"a":confirmed("a","score","1:0","5"),"b":confirmed("b","score",status="void")}
        legs=[locked("a","score",["1:0"]),locked("b","score",["1:0","0:0"])]
        self.assertEqual(b.evaluate(legs,fixtures,FINAL)["return"],325)
        fixtures["a"]=confirmed("a","score",status="void")
        self.assertEqual(b.evaluate(legs,fixtures,FINAL)["status"],"void")
    def test_no_model_when_no_full_market_price(self):
        self.assertIsNone(b.devig({"3":2,"1":3},b.OPTIONS["handicap"]))
    def test_api_budget_limits_reads(self):
        from unittest.mock import patch
        helper=b.NorthAPI("test-not-a-real-key",{},NOW)
        helper.limit=2
        with patch.object(b.pipeline,"api_get",return_value={"_status":200,"response":[1]}) as get:
            self.assertEqual(helper.get("/fixtures?date=x"),[1])
            helper.get("/fixtures?date=y")
            self.assertEqual(helper.get("/fixtures?date=z"),[])
            self.assertEqual(get.call_count,2)
        self.assertEqual(helper.usage[helper.day],2)
    def test_model_mass_and_tail(self):
        d=b.model_distributions(1.6,1.2,-.08,-1)
        for market,dist in d.items():self.assertAlmostEqual(sum(dist.values()),1)
        self.assertGreater(d["goals"]["7+"],0)

if __name__=="__main__":unittest.main()
