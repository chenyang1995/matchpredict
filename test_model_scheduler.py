"""Offline scheduler regression. All fixtures, rates and responses synthetic."""
import json
import unittest
from datetime import datetime,timedelta
from unittest.mock import patch
import comparison,pipeline
from research_epoch import META,CST
NOW=datetime(2026,12,26,13,45,tzinfo=CST)

def fixture(i,at=NOW):
    return {"fixture":{"id":i,"status":{"short":"NS"},"date":(at+timedelta(hours=5)).isoformat()},
            "teams":{"home":{"id":100+i,"name":"Home"},"away":{"id":200+i,"name":"Away"}}}

def row(i,at=NOW):
    return {**META,"api_fixture_id":i,"official_match_id":str(i),"match_no":f"周六{i:03d}",
       "kickoff":(NOW+timedelta(hours=5)).strftime("%Y-%m-%d %H:%M"),
       "cutoff":(NOW+timedelta(hours=4)).strftime("%Y-%m-%d %H:%M"),
       "home":"甲","away":"乙","league":"测试","sale_verified":True,
       "quote_at":at.isoformat(),"sale_source_at":at.isoformat(),"started":False,
       "model_points":{"主胜":55,"平":25,"客胜":20},"market_points":{"主胜":60,"平":25,"客胜":15},
       "pick":["主胜","平"],"single_pick":["主胜"],"odds":{"home":1.65,"draw":3.5,"away":4.8}}

def fake_collect(f,r,get,k):
    for x in range(3):get(f"/synthetic-profile/{r['api_fixture_id']}/{x}")
    return [{"games":5,"form":0.1},{"games":5,"form":-0.1}]

class Scheduler(unittest.TestCase):
    def test_daily_reserve_and_genuine_provider_throttle(self):
        pipeline.reset_budget();pipeline._api.update(spent=180,remaining=6436)
        pipeline.configure_model_budget([row(1)],NOW)
        reserve=pipeline._api["daily_reserve"]
        self.assertGreater(reserve,350);self.assertLess(reserve,6436)
        with patch.object(pipeline,'time') as tm,patch.object(pipeline,'http_get',return_value=(200,{'x-ratelimit-requests-limit':'7500','x-ratelimit-requests-remaining':'6435','x-ratelimit-remaining':'299'},b'{"response":[]}')) as http:
            tm.monotonic.return_value=1
            self.assertEqual(pipeline.api_get('/beyond-old-fixed-cap','offline')['_status'],200)
            self.assertEqual(http.call_count,1)
            pipeline._api.update(remaining=reserve)
            r=pipeline.api_get('/daily-reserve','offline')
            self.assertEqual(r['_remaining'],reserve);self.assertTrue(r['_local_budget']);self.assertEqual(r['_limit_reason'],'daily_reserve_protected')
            self.assertEqual(http.call_count,1)
            pipeline._api.update(remaining=6435,minute_remaining=1)
            self.assertEqual(pipeline.api_get('/minute-protection','offline')['_limit_reason'],'minute_quota_protected')
            self.assertEqual(http.call_count,1)
        pipeline.reset_budget();pipeline._api.update(remaining=6436)
        with patch.object(pipeline,'http_get',return_value=(429,{'x-ratelimit-requests-remaining':'6435'},b'{"errors":{"rate":"limit"}}')) as http:
            self.assertEqual(pipeline.api_get('/provider-429','offline')['_status'],429)
            self.assertEqual(pipeline._api['remaining'],6435)
            self.assertTrue(pipeline.api_get('/no-retry','offline')['_local_budget'])
            self.assertEqual(http.call_count,1)

    def test_aliases_only_match_verified_team_names(self):
        at='2026-12-26T12:30:00+00:00'
        for home,away,english_home,english_away in [
            ('谢菲联','米堡','Sheffield United','Middlesbrough'),
            ('查尔顿','南安普敦','Charlton Athletic','Southampton')]:
            r={'home':home,'away':away,'kickoff':'2026-12-26 20:30'}
            correct={'fixture':{'id':42,'date':at},'teams':{'home':{'name':english_home},'away':{'name':english_away}}}
            wrong={'fixture':{'id':43,'date':at},'teams':{'home':{'name':english_home},'away':{'name':english_away+' U21'}}}
            wrong_time={'fixture':{'id':44,'date':'2026-12-27T12:30:00+00:00'},'teams':correct['teams']}
            self.assertEqual(pipeline.choose_fixture(r,[wrong,wrong_time,correct]),correct)
            self.assertIsNone(pipeline.choose_fixture(r,[wrong,wrong_time]))

    def test_budget_interruption_never_makes_lock(self):
        r=row(1);f=fixture(1);h={};s=comparison.capture_session()
        calls=[]
        def request(path):
            calls.append(path)
            return {"_status":429,"_local_budget":True,"_remaining":6436,"response":[]}
        with patch.object(comparison,'collect',fake_collect):
            comparison.capture([r],h,[f],NOW,request,lambda:NOW,session=s)
        self.assertFalse(h['comparison']);self.assertTrue(s['blocked']);self.assertEqual(len(calls),1)
        
    def test_offline_ordering_and_complete_open_slate(self):
        """Synthetic endpoint costs, not measured production requests.
        Same 15 shared + 10 base + 3 profile per fixture. Previous 180 fixed
        limit completes five of 15 after base phase. Actual remaining unlocks
        only genuine calls and no artificial 180/90 cap in new scan."""
        def run(count):
            pipeline.reset_budget();remaining=6436
            def mock_http(url,headers=None):
                nonlocal remaining
                remaining-=1
                return 200,{'x-ratelimit-requests-limit':'7500','x-ratelimit-requests-remaining':str(remaining),'x-ratelimit-remaining':'299'},json.dumps({'response':[]}).encode()
            h={};rs=[row(i) for i in range(1,count+1)];fs=[fixture(i) for i in range(1,count+1)]
            order=sorted(zip(rs,fs),key=lambda x:comparison.capture_priority(x[0],x[1],{},NOW))
            session=comparison.capture_session()
            with patch.object(pipeline,'http_get',mock_http),patch.object(pipeline.time,'sleep'),patch.object(comparison,'collect',fake_collect):
                for i in range(15):pipeline.api_get('/synthetic-shared/'+str(i),'offline')
                pipeline.configure_model_budget(rs,NOW)
                for r,f in order:
                    for i in range(10):pipeline.api_get(f"/synthetic-base/{r['api_fixture_id']}/{i}",'offline')
                    comparison.capture([r],h,[f],NOW,lambda p:pipeline.api_get(p,'offline'),lambda:NOW,session=session)
            current=[p for p in h['comparison'] if p['at']==NOW.isoformat(timespec='seconds')]
            self.assertEqual(len(current),count)
            self.assertEqual(pipeline._api['spent'],15+count*13) # no top-up requests
            self.assertGreater(pipeline._api['remaining'],pipeline._api['daily_reserve'])
            self.assertLess(7500-pipeline._api['remaining'],7500)
            print('synthetic full current scan',count,'locks','actual requests',pipeline._api['spent'])
        old=max(0,(180-(15+15*10))//3)
        self.assertEqual(old,5)
        run(17);run(27)

    def test_base_interruption_refuses_forecast(self):
        r=row(1);r['base_budget_interrupted']=True;h={}
        with patch.object(comparison,'collect',side_effect=AssertionError('must not collect')):
            comparison.capture([r],h,[fixture(1)],NOW,lambda p:{},lambda:NOW)
        self.assertFalse(h['comparison'])
        self.assertFalse(comparison.production(r,{'version':150},None,NOW))

    def test_provider_quota_unknown_fails_closed(self):
        pipeline.reset_budget()
        with patch.object(pipeline,'http_get',return_value=(200,{},b'{"response":[]}')) as http:
            pipeline.api_get('/first-existing-lookup','offline')
            self.assertEqual(pipeline.api_get('/no-reported-quota','offline')['_limit_reason'],'daily_header_unknown')
            self.assertEqual(http.call_count,1)

    def test_urgent_cutoff_and_never_seen_order(self):
        rows=[row(1),row(2),row(3)];rows[2]['cutoff']=(NOW+timedelta(minutes=50)).isoformat()
        old={1:{'at':NOW.isoformat()},3:{'at':NOW.isoformat()}}
        ranked=sorted(rows,key=lambda r:comparison.capture_priority(r,fixture(r['api_fixture_id']),old,NOW))
        self.assertEqual([r['api_fixture_id'] for r in ranked],[3,2,1])
if __name__=='__main__':unittest.main()
