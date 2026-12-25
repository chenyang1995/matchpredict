"""Synthetic provenance fixtures, no provider requests or real bets."""
from datetime import timedelta
import unittest
from copy import deepcopy
from research_epoch import START,META
from sale_fresh import forecast_ready
from external_quote_audit import evaluate,ready,SCHEMA,verified_external_books


def evidence(row,f,now):
    fid=f['fixture']['id'];teams=f['teams'];official=row['official_match_id']
    def quote(url,odds):return {'market':'1X2','phase':'prematch','timestamp_kind':'provider_quote_update','source_at':now.isoformat(),'source_url':url,'odds':dict(odds)}
    prices={k:row['odds'][k] for k in ('home','draw','away')}
    return {'official_match_id':official,'api_fixture_id':fid,'home_team_id':teams['home']['id'],'away_team_id':teams['away']['id'],
            'kickoff_at':(now+timedelta(hours=1)).isoformat() if not row.get('kickoff') else __import__('sale_fresh').strict_time(row['kickoff']).isoformat(),
            'official_quote':{**quote('https://webapi.sporttery.cn/example',prices),'official_match_id':official},
            'external_quotes':[{**quote('https://example.invalid/synthetic',prices),'api_fixture_id':fid,'bookmaker_id':x,'independent_operator_id':x} for x in ('synthetic-A','synthetic-B')]}


class TestQuotes(unittest.TestCase):
    def setUp(self):
        self.now=START+timedelta(minutes=1);kick=self.now+timedelta(hours=1)
        self.row={**META,'official_match_id':'s-1','sale_verified':True,'quote_at':self.now.isoformat(),'sale_source_at':self.now.isoformat(),
          'kickoff':kick.isoformat(),'cutoff':(kick-timedelta(minutes=1)).isoformat(),'odds':{'home':2,'draw':3,'away':4},
          'forecast_version':150,'forecast_revision':'s-r','forecast_at':self.now.isoformat()}
        self.f={'fixture':{'id':1,'status':{'short':'NS'}},'teams':{'home':{'id':2},'away':{'id':3}}}
        self.doc=evidence(self.row,self.f,self.now)
    def audit(self,x=None):return evaluate(self.row,self.f,[x or self.doc],self.now)
    def test_external_direction_inputs_survive_official_price_change(self):
        books=verified_external_books(self.row,self.f,[self.doc],self.now)
        self.assertIsNotNone(books)
        changed=deepcopy(self.row);changed["odds"]["home"]=8.0
        self.assertEqual(books,verified_external_books(changed,self.f,[self.doc],self.now))
        self.assertFalse(ready(evaluate(changed,self.f,[self.doc],self.now)[0],self.now))
        duplicate=deepcopy(self.doc);duplicate["external_quotes"][1]["independent_operator_id"]=duplicate["external_quotes"][0]["independent_operator_id"]
        self.assertIsNone(verified_external_books(self.row,self.f,[duplicate],self.now))

    def test_comparable_aggregate_only_and_expires(self):
        a,b=self.audit();self.assertTrue(ready(a,self.now));self.assertEqual(a['source_count'],2)
        self.assertEqual(a['max_absolute_difference_pp'],0);self.assertEqual(a['max_age_seconds'],0)
        self.assertEqual(a['price_comparison']['overround_gap_pp'],0)
        self.assertTrue(ready(a,self.now+timedelta(minutes=6)))
        self.assertFalse(ready(a,self.now+timedelta(hours=49)))
        self.assertNotIn('external_quotes',a);self.assertNotIn('bookmaker_id',str(a))
        self.assertEqual(len(b['books']),2)
        self.assertTrue(forecast_ready({**self.row,'external_quote_audit':a},self.now))
        self.assertTrue(forecast_ready({**self.row,'external_quote_audit':a},self.now+timedelta(minutes=6)))
        self.assertFalse(forecast_ready({**self.row,'external_quote_audit':a},self.now+timedelta(minutes=16)))
    def test_asynchronous_provider_snapshots_accepted_before_cutoff(self):
        self.doc['external_quotes'][0]['source_at']=(self.now-timedelta(minutes=38)).isoformat()
        self.doc['external_quotes'][0]['timestamp_kind']='provider_snapshot_update'
        self.doc['external_quotes'][1]['source_at']=(self.now-timedelta(hours=2)).isoformat()
        a,b=self.audit();self.assertTrue(ready(a,self.now));self.assertEqual(a['max_skew_seconds'],7200)
        self.assertEqual(a['source_count'],2);self.assertEqual(len(b['books']),2)
        self.doc['external_quotes'][1]['source_at']=(self.now+timedelta(minutes=1)).isoformat()
        self.assertFalse(ready(self.audit()[0],self.now))
    def test_price_discount_not_probability_difference(self):
        from external_quote_audit import price_comparison,devig
        base=(2.0,3.0,4.0);discount=tuple(v*.9 for v in base)
        p=price_comparison(discount,[base,base])
        self.assertGreater(p['overround_gap_pp'],0)
        self.assertLess(p['official_return_index_percent'],p['external_return_index_from_median_percent'])
        for a,b in zip(devig(discount),devig(base)):self.assertAlmostEqual(a,b)
    def test_difference_is_review_not_claim(self):
        self.doc['external_quotes'][0]['odds']={'home':8,'draw':3,'away':1.2}
        a,b=self.audit();self.assertEqual(a['status'],'review');self.assertEqual(a['label'],'价格差异需核验');self.assertIsNone(b)
        self.assertFalse(ready(a,self.now))
    def test_source_times_market_identity_and_independence(self):
        for key,value in [('source_at',None),('timestamp_kind','fetched_at'),('phase','live'),('market','handicap'),('api_fixture_id',999),('source_at',(self.now-timedelta(hours=49)).isoformat())]:
            d=deepcopy(self.doc);d['external_quotes'][0][key]=value
            a,b=self.audit(d);self.assertEqual(a['status'],'pending');self.assertIsNone(b)
        d=deepcopy(self.doc);d['external_quotes'][1]['independent_operator_id']=d['external_quotes'][0]['independent_operator_id']
        self.assertEqual(self.audit(d)[0]['source_count'],0)
        d=deepcopy(self.doc);d['official_quote']['source_at']=None
        self.assertEqual(self.audit(d)[0]['status'],'pending')
        d=deepcopy(self.doc);d['official_quote']['odds']['home']=1.2
        self.assertEqual(self.audit(d)[0]['status'],'pending')
        a,b=evaluate(self.row,self.f,[],self.now);self.assertFalse(ready(a,self.now));self.assertIsNone(b)


if __name__=='__main__':unittest.main()
