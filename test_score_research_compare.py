"""Tests of the offline-only model comparison."""
import unittest
from importlib.util import find_spec
if find_spec("numpy") is None or find_spec("scipy") is None:
    raise unittest.SkipTest("Optional offline research dependencies not installed")
import tempfile
from pathlib import Path
from datetime import timedelta
import numpy as np
from score_research_bivariate import bp_dist
from score_research_compare import START,END,split,load_archive,score_metrics,aggregate,GRID,MODELS
from pacecal_shadow import conditional_scores,calibrated_totals
from pacecal_runtime import grid
from pipeline import tau

class ScoreResearchTests(unittest.TestCase):
    def test_train_cutoff_excludes_recent_and_test_fixtures(self):
        rows=[(1,2,0,0,START+t) for t in (timedelta(hours=-4),timedelta(hours=-3),timedelta(hours=-1),timedelta(0),timedelta(hours=1))]
        train,test=split(rows,START,END)
        self.assertEqual(train,rows[:1])
        self.assertEqual(test,rows[3:])

    def test_archive_is_content_pinned(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"wrong.json";p.write_text("{}")
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                load_archive(p)

    def test_bivariate_independence_limit_and_positive_covariance(self):
        q=bp_dist(1.4,1.1,0)
        x=np.arange(GRID)
        self.assertAlmostEqual(q.sum(),1.)
        self.assertTrue(np.allclose(q,np.outer(q.sum(axis=1),q.sum(axis=0))))
        q=bp_dist(1.4,1.1,.2)
        covariance=np.sum(q*np.outer(x,x))-(x@q.sum(axis=1))*(x@q.sum(axis=0))
        self.assertAlmostEqual(covariance,.2,places=8)

    def test_pacecal_distribution_preserves_eight_total_buckets(self):
        q=np.asarray(grid(1.4,1.1,-.08,tau,n=GRID));q/=q.sum()
        target=calibrated_totals(2.8)
        p=conditional_scores(q.tolist(),target)
        m=score_metrics(p,3,4)
        self.assertTrue(np.allclose(m["forecast_bucket"],target))
        self.assertEqual(m["actual_bucket"][-1],1)

    def test_perfect_distribution_errors_zero_and_no_empty_metrics_fabricated(self):
        q=np.zeros((GRID,GRID));q[4,4]=1.
        r=score_metrics(q,4,4)
        s=aggregate([r,r])
        for key in ("score_logloss","goal_logloss","goal_RPS","goal_Brier","mean_abs_bucket_error_pp"):
            self.assertAlmostEqual(s[key],0.)
        self.assertEqual(aggregate([]),{"n":0})
        self.assertEqual(len(MODELS),3)

    def test_invalid_matrix_rejected(self):
        with self.assertRaises(ValueError):score_metrics(np.ones((GRID,GRID)),0,0)

if __name__=="__main__": unittest.main()
