"""North shared quota checks; all network and persisted input mocked."""
import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
import beidan,pipeline
NOW=datetime.fromisoformat('2026-12-26T14:05:00+08:00')
class SharedNorthQuota(unittest.TestCase):
    def helper(self,h=None):
        board={'board':[{'sale_verified':True,'cutoff':(NOW+timedelta(hours=18)).isoformat(),'started':False}]}
        with patch.object(beidan,'read',side_effect=lambda path,default:board if path.name=='board.json' else default):
            return beidan.NorthAPI('offline',{} if h is None else h,NOW)
    def test_real_more_than_30_and_300_daily_no_duplicate_calls(self):
        h={'api_usage_utc':{NOW.astimezone(beidan.timezone.utc).date().isoformat():299}}
        n=self.helper(h);left=6436
        def response(url,headers=None):
            nonlocal left
            left-=1
            return 200,{'x-ratelimit-requests-limit':'7500','x-ratelimit-requests-remaining':str(left),'x-ratelimit-remaining':'299'},json.dumps({'response':[{'synthetic':True}]}).encode()
        with patch.object(pipeline,'http_get',side_effect=response) as call,patch.object(pipeline.time,'sleep'):
            for i in range(40):self.assertTrue(n.get(f'/offline/{i}'))
            self.assertTrue(n.get('/offline/0')) # cached
            self.assertEqual(call.call_count,40);self.assertEqual(n.calls,40)
            self.assertEqual(h['api_usage_utc'][n.day],339)
            self.assertGreater(pipeline._api['daily_reserve'],350)
    def test_real_reserve_and_provider_throttle(self):
        n=self.helper()
        with patch.object(pipeline,'http_get',return_value=(200,{'x-ratelimit-requests-remaining':'6435','x-ratelimit-remaining':'299'},b'{"response":[1]}')) as call,patch.object(pipeline.time,'sleep'):
            self.assertEqual(n.get('/first'),[1])
            reserve=pipeline._api['daily_reserve'];pipeline._api['remaining']=reserve
            self.assertEqual(n.get('/denied'),[]);self.assertTrue(n.blocked)
            self.assertEqual(n.get('/second-denied'),[])
            self.assertEqual(n.get('/first'),[1]) # genuine prior cache only
            self.assertEqual(call.call_count,1);self.assertEqual(n.calls,1)
        n=self.helper()
        with patch.object(pipeline,'http_get',return_value=(429,{'x-ratelimit-requests-remaining':'6435'},b'{"errors":{"rate":"limit"}}')) as call:
            self.assertEqual(n.get('/provider-throttle'),[])
            self.assertTrue(n.blocked);self.assertEqual(n.get('/no-retry'),[])
            self.assertEqual(call.call_count,1);self.assertEqual(n.calls,1)
    def test_interrupted_model_fit_not_fake(self):
        n=self.helper()
        f={'league':{'id':1,'season':2026},'teams':{'home':{'id':2},'away':{'id':3}}}
        def interrupted(*args):n.blocked=True;return []
        with patch.object(n,'match',return_value=f),patch.object(n,'get_rows',side_effect=interrupted),patch.object(pipeline,'fit_dixon_coles',side_effect=AssertionError('no partial fit')):
            self.assertIsNone(n.rates({'home':'A','away':'B'}))
if __name__=='__main__':unittest.main()
