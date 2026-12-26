import unittest,json
from datetime import datetime,timedelta
from research_epoch import META
import api_market_adapter as a
import comparison,pipeline,research_refresh
NOW=datetime.fromisoformat('2026-12-26T14:15:00+08:00')
KICK=(NOW+timedelta(hours=5)).isoformat();CUT=(NOW+timedelta(hours=4)).isoformat()
def match():return {**META,'official_match_id':'123','sale_verified':True,'quote_at':NOW.isoformat(),'sale_source_at':NOW.isoformat(),'kickoff':KICK,'cutoff':CUT,'home':'谢菲联','away':'米堡','odds':{'home':1.8,'draw':3.5,'away':4.1}}
def fixture():return {'fixture':{'id':999,'date':KICK,'status':{'short':'NS'}},'teams':{'home':{'id':11,'name':'Sheffield Utd'},'away':{'id':12,'name':'Middlesbrough FC'}}}
def book(i,n,home='1.8',draw='3.5',away='4.2'):
 return {'id':i,'name':n,'bets':[{'id':1,'name':'Match Winner','values':[{'value':'Home','odd':home},{'value':'Draw','odd':draw},{'value':'Away','odd':away}]}]}
def payload():return {'_status':200,'errors':[],'parameters':{'fixture':'999'},'response':[{'fixture':{'id':999,'date':KICK},'update':(NOW-timedelta(hours=3)).isoformat(),'bookmakers':[book(1,'Bet365'),book(2,'William Hill'),book(3,'888sport','2.1'),book(4,'Unknown'),book(5,'Bwin')]}]}
def parse(p=None,m=None,f=None):return a.adapt(m or match(),f or fixture(),p or payload(),NOW,pipeline.alias_hits)
class TestMarket(unittest.TestCase):
 def test_valid_independent_quotes(self):
  books,e=parse();self.assertEqual(e['source_count'],3);self.assertEqual(len(books['books']),3);self.assertEqual(e['provider_snapshot_at'],(NOW-timedelta(hours=3)).isoformat());self.assertAlmostEqual(sum(e['probabilities'].values()),1);self.assertEqual(e['snapshot_age_seconds'],10800)
  self.assertNotIn('William Hill',json.dumps(e));self.assertNotIn('books',e)
  self.assertAlmostEqual(comparison.external_market(books)[0],e['probabilities']['home'])
 def test_bad_time_identity_and_missing_markets(self):
  for mutate in [lambda z:z['response'][0].pop('update'),lambda z:z['response'][0].update(update=(NOW+timedelta(seconds=1)).isoformat()),lambda z:z['response'][0].update(update=(NOW-timedelta(hours=49)).isoformat()),lambda z:z['response'][0]['fixture'].update(id=998),lambda z:z['response'][0]['fixture'].update(date=(NOW+timedelta(hours=6)).isoformat()),lambda z:z['response'][0].update(bookmakers=[book(1,'William Hill'),book(2,'888sport')]),lambda z:z['response'][0].update(bookmakers=[book(1,'Bet365'),book(1,'William Hill'),book(3,'Bwin')])]:
   z=payload();mutate(z);self.assertEqual(parse(z),(None,None))
  f=fixture();f['teams']['away']['name']='Middlesbrough U21';self.assertEqual(parse(f=f),(None,None))
  f=fixture();f['fixture']['status']['short']='1H';self.assertEqual(parse(f=f),(None,None))
 def test_same_group_never_extra_vote(self):
  z=payload();z['response'][0]['bookmakers']=[book(1,'William Hill'),book(2,'888sport'),book(3,'Bet365')];_,e=parse(z);self.assertEqual(e['source_count'],2)
 def test_alias_exact(self):
  for cn,en in [('谢菲联','Sheffield Utd'),('米堡','Middlesbrough FC'),('吉维森特','Gil Vicente'),('葡国民','Nacional')]:
   self.assertTrue(pipeline.alias_hits(cn,en));self.assertFalse(pipeline.alias_hits(cn,en+' U21'))
 def test_hash_only_derived_aggregate(self):
  b,e=parse();r=match();r.update(book_odds=b,external_market_evidence=e,model_points={'主胜':55,'平':25,'客胜':20});one=research_refresh.inputs(r);r['book_odds']={'books':[{'home':100,'draw':3,'away':2}]};self.assertEqual(one,research_refresh.inputs(r))
 def test_terms_no_raw_public_output(self):
  from pathlib import Path
  s=Path('pipeline.py').read_text();self.assertIn('"book_odds": None',s);self.assertIn('api_market.adapt(match,fixture,payload',s)
  b,e=parse();r=match();r.update(api_fixture_id=999,book_odds=b,external_market_evidence=e,model_points={'主胜':55,'平':25,'客胜':20})
  # Full comparison lock retains only safe aggregate, never names, IDs, prices by individual book.
  pair=comparison.make_pair(r,[{},{}],NOW)
  self.assertEqual(pair['external_market_evidence'],e)
  self.assertNotIn('book_odds',pair)
if __name__=='__main__':unittest.main()
