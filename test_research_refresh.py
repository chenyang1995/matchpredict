import unittest,copy
from datetime import timedelta
import research_refresh as r,comparison
NOW=r.dt("2026-12-24T12:00:00+08:00")
def row():
    lineup=[{'team':{'id':team},'startXI':[{'player':{'id':team*100+i,'pos':'D'}}for i in range(11)]}for team in (1,2)]
    return {'kickoff':'2026-12-24 20:00','model_points':{'主胜':60,'平':25,'客胜':15},
      'odds':{'home':1.8,'draw':3.5,'away':5.},'_lineups':lineup,'_needs':{},'_missing':{},'_profiles':[{'form':.2},{'form':-.2}]}
def frozen(x):return {'at':(NOW-timedelta(minutes=20)).isoformat(),'research_profile_key':r.inputs(x)['profile_key'],
                     'profiles':[{'confirmed':True,'form':.2},{'confirmed':True,'form':-.2}]}
class Refresh(unittest.TestCase):
    def test_market_update_recomputes_not_overwrites(self):
        x=row();prior=frozen(x);before=copy.deepcopy(prior)
        a=r.refresh(x,prior,NOW,comparison.forecast)
        x['odds']['home']=2.3
        b=r.refresh(x,prior,NOW,comparison.forecast)
        self.assertTrue(a['available'] and b['available'])
        self.assertNotEqual(a['input_revision'],b['input_revision'])
        self.assertEqual(a['points'],b['points'])
        x['book_odds']={'books':[{'home':1.8,'draw':3.5,'away':5.},{'home':1.9,'draw':3.6,'away':4.9}]}
        c=r.refresh(x,prior,NOW,comparison.forecast)
        self.assertTrue(c['available'])
        self.assertNotEqual(a['points'],c['points'])
        self.assertEqual(prior,before)
    def test_lineup_change_invalid_until_current_profile(self):
        x=row();prior=frozen(x)
        x['_lineups'][0]['startXI'][0]['player']['id']=999
        a=r.refresh(x,prior,NOW,comparison.forecast)
        self.assertFalse(a['available'])
        b=r.refresh(x,prior,NOW,comparison.forecast,lambda:[{'confirmed':True,'form':.1},{'confirmed':True,'form':-.2}])
        self.assertTrue(b['available'])
        c=r.refresh(x,prior,NOW,comparison.forecast,lambda:[{'confirmed':False},{}])
        self.assertFalse(c['available'])
    def test_motivation_change_invalidates(self):
        x=row();prior=frozen(x);x['_needs']={'home':'must_win'}
        self.assertFalse(r.refresh(x,prior,NOW,comparison.forecast)['available'])
    def test_old_profile_or_past_never_valid(self):
        x=row();prior=frozen(x);prior['at']=(NOW-timedelta(hours=7)).isoformat()
        self.assertFalse(r.refresh(x,prior,NOW,comparison.forecast)['available'])
        x=row();x['kickoff']='2026-12-24 10:00'
        self.assertFalse(r.refresh(x,frozen(x),NOW,comparison.forecast)['available'])
if __name__=='__main__':unittest.main()
