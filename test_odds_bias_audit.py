"""Synthetic, offline regression tests; not actual match observations."""
from datetime import timedelta
import unittest
from unittest.mock import patch
from research_epoch import START, META
from odds_bias_audit import describe
import pipeline


def sample():
    at=START+timedelta(minutes=1);kick=at+timedelta(hours=1)
    row={**META,"kickoff":kick.strftime("%Y-%m-%d %H:%M"),"match_no":"周四001","home":"示例甲","away":"示例乙",
         "official_match_id":"synthetic-1","api_fixture_id":1,"sale_verified":True,"cutoff":(kick-timedelta(minutes=5)).isoformat(),
         "quote_at":at.isoformat(),"sale_source_at":at.isoformat(),"forecast_at":at.isoformat(),"locked_at":at.isoformat(),
         "forecast_version":150,"forecast_revision":"synthetic-v150","odds":{"home":1.4,"draw":4,"away":8},
         "points":{"主胜":60,"平":25,"客胜":15}}
    result={**row,"score":"2:1","result":"主胜","settled":True,"official_confirmation":True,"official_issue":"synthetic-issue",
            "result_source":"https://www.sporttery.cn/","confirmed_at":(kick+timedelta(hours=2)).isoformat()}
    diag={**row,"model_points":{"主胜":55,"平":25,"客胜":20}}
    return row,result,diag,kick+timedelta(hours=3)


def archive_sample(authorized=True):
    row,result,diag,now=sample()
    current={**row,"model_points":diag["model_points"],"market_points":pipeline.to_points(pipeline.devig(row["odds"])),
             "pick":["主胜","平"],"single_pick":["主胜"],"_profiles":[{"private":"must-not-export"}],"book_odds":{"private":"must-not-export"}}
    history={}
    with patch.dict('os.environ',{"MATCHPREDICT_PUBLIC_DATA_AUTHORIZED":"true" if authorized else "false"}),patch.object(pipeline,"now_cst",return_value=datetime_from(row["locked_at"])):
        pipeline.record_sale(history,[current],"2026-12-24")
    return history['sale'][0],result,current,now


class Audit(unittest.TestCase):
    def test_empty_is_unknown_not_zero_error(self):
        d=describe({},START,league_results={"x":{"rows":[{}]}})
        self.assertEqual(d['status'],'no_settled_samples')
        self.assertEqual(d['selection_bias']['status'],'not_assessed')
        self.assertEqual(d['selection_bias']['training_rows'],1)
        self.assertEqual(d['market_dependency']['status'],'structural_overlap_observed_effect_unmeasured')
        self.assertTrue(all(p['shared_market_information'] for p in d['market_dependency']['paths']))
        self.assertIsNone(d['market_dependency']['independent_evidence_count'])
        self.assertEqual(d['market_dependency']['stability_rule']['distinct_snapshots_required'],3)
        self.assertTrue(all(b['signed_calibration_error'] is None for b in d['by_quote_band'].values()))
        self.assertIsNone(d['probability_errors']['market']['brier'])

    def test_bands_and_three_paired_vectors(self):
        row,result,diag,now=archive_sample()
        d=describe({'sale':[row,row], 'draws':[result], 'diagnostics':[diag]},now)
        self.assertEqual(d['counts']['settled_official_fixtures'],1)
        self.assertEqual(d['counts']['duplicate_official_id'],1)
        self.assertEqual(sum(b['outcome_quotes'] for b in d['by_quote_band'].values()),3)
        self.assertEqual(d['by_quote_band']['1.00–<1.50']['observed_frequency'],1)
        self.assertEqual(d['by_quote_band']['≥5.00']['observed_frequency'],0)
        self.assertTrue(all(e['fixtures']==1 for e in d['same_lock_paired_errors'].values()))
        self.assertEqual(d['counts']['complete_same_lock_three_vectors'],1)
        self.assertAlmostEqual(d['probability_errors']['independent']['brier'],.305,places=6)

    def test_reject_unofficial_changed_revision_and_missing_vector(self):
        row,result,diag,now=archive_sample()
        d=describe({'sale':[row], 'draws':[{**result,'official_confirmation':False}], 'diagnostics':[diag]},now)
        self.assertEqual(d['counts']['pending_official_result'],1)
        self.assertEqual(d['counts']['settled_official_fixtures'],0)
        tampered={**row,'probability_archive':{**row['probability_archive'],'forecast_revision':'other'}}
        d=describe({'sale':[tampered], 'draws':[result], 'diagnostics':[diag]},now)
        self.assertEqual(d['counts']['missing_same_lock_independent_vector'],1)
        self.assertEqual(d['same_lock_paired_errors']['independent']['fixtures'],0)
        self.assertEqual(d['probability_errors']['market']['fixtures'],1)
        self.assertEqual(describe({'sale':[{**row,'research_epoch':'old'}]},now)['counts']['invalid_lock_or_odds'],1)

    def test_atomic_probability_archive_permission_and_no_backfill(self):
        row,result,current,now=archive_sample()
        self.assertEqual(row['model_points'],current['model_points'])
        self.assertEqual(row['market_points'],current['market_points'])
        self.assertEqual(row['points'],current['points'])
        self.assertEqual(row['probability_archive']['captured_at'],row['locked_at'])
        self.assertNotIn('_profiles',row);self.assertNotIn('book_odds',row)
        current['model_points']['主胜']=10
        self.assertEqual(row['model_points']['主胜'],55)
        old,_,current,_=archive_sample(False)
        self.assertNotIn('probability_archive',old)
        self.assertNotIn('model_points',old)
        history={'sale':[old]}
        with patch.dict('os.environ',{'MATCHPREDICT_PUBLIC_DATA_AUTHORIZED':'true'}),patch.object(pipeline,'now_cst',return_value=datetime_from(old['locked_at'])):
            pipeline.record_sale(history,[current],"2026-12-24")
        self.assertEqual(history['sale'],[old]);self.assertNotIn('probability_archive',old)
        d=describe({'sale':[old],'draws':[result],'diagnostics':[current]},now)
        self.assertEqual(d['counts']['missing_same_lock_independent_vector'],1)
        self.assertEqual(d['same_lock_paired_errors']['independent']['fixtures'],0)

    def test_invalid_quote_vector_and_stale_sale_never_archive(self):
        row,_,current,_=archive_sample()
        now=datetime_from(row['locked_at'])
        history={}
        invalid={**current,'market_points':{'主胜':34,'平':33,'客胜':33}}
        with patch.dict('os.environ',{'MATCHPREDICT_PUBLIC_DATA_AUTHORIZED':'true'}),patch.object(pipeline,'now_cst',return_value=now):
            pipeline.record_sale(history,[invalid],"2026-12-24")
        self.assertNotIn('probability_archive',history['sale'][0])
        history={}
        with patch.dict('os.environ',{'MATCHPREDICT_PUBLIC_DATA_AUTHORIZED':'true'}),patch.object(pipeline,'now_cst',return_value=now+timedelta(minutes=16)):
            pipeline.record_sale(history,[current],"2026-12-24")
        self.assertEqual(history['sale'],[])

    def test_current_stability_is_not_price_level_guard(self):
        row,_,_,_=sample();at=datetime_from(row['quote_at'])
        def label(opening,previous,current):
            return pipeline.move_label('home',{'opening':{'home':opening,'ts':(at-timedelta(minutes=20)).isoformat()},
                                     'previous':{'home':previous,'ts':(at-timedelta(minutes=10)).isoformat()},
                                     'current':{'home':current,'ts':at.isoformat()}})
        for level in (1.28,4.5):self.assertTrue(label(level,level,level)[0].startswith('稳定已核实'))
        only={'current':{'home':1.28,'ts':at.isoformat()}}
        self.assertEqual(pipeline.move_label('home',only),('稳定性未核实',False))
        self.assertTrue(label(3.0,3.0,1.28)[0].startswith('高危降水'))
        self.assertTrue(label(3.0,3.0,1.28)[1])
        self.assertTrue(label(1.28,1.28,3.0)[1])
        self.assertTrue(label(1.28,3.0,2.0)[0].startswith('高危双向波动'))
        self.assertTrue(label(2,2.10,2.16)[0].startswith('稳定已核实')) # exactly +8%, not greater
        self.assertTrue(label(2,1.90,1.84)[0].startswith('稳定已核实')) # exactly -8%, not greater
        prior={'home':1.28,'ts':(at-timedelta(minutes=10)).isoformat()}
        self.assertTrue(pipeline.move_label('home',{'current':only['current'],'opening':prior,'previous':prior})[0].startswith('稳定性未核实'))
        self.assertEqual(pipeline.move_label('home',{'current':'bad'}),('稳定性未核实',False))


def datetime_from(s):
    from datetime import datetime
    return datetime.fromisoformat(s)


if __name__=='__main__':unittest.main()
