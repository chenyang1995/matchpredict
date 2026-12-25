"""Reproducible, offline aggregate evaluation of historical score distributions.
No per-match forecast outputs, network, production pipeline execution or ledger writes.
"""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime,timedelta,timezone
import hashlib,json,math
from pathlib import Path
import numpy as np
import pipeline as baseline
from pacecal_shadow import fit_pace,expected_total,calibrated_totals,conditional_scores,CALIBRATION_CUTOFF,MODEL_ID
from pacecal_runtime import grid
from score_research_bivariate import bp_fit,bp_dist

UTC=timezone.utc
START=datetime(2026,10,1,tzinfo=UTC)
END=datetime(2027,1,1,tzinfo=UTC)
BUFFER=timedelta(hours=3)
MODELS=(MODEL_ID,"dc365-baseline","bp180-independent")
GRID=24
GIDX=np.minimum(np.add.outer(np.arange(GRID),np.arange(GRID)),7)
EXPECTED_HASH="2e46a0e62d2a37aec464dc7ae5b5d74159bb364fa4050e47779a534fdda4af7f"

def load_archive(path):
    raw=path.read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    if digest!=EXPECTED_HASH:
        raise ValueError("Frozen historical archive SHA-256 mismatch; new dataset requires a separately declared study")
    leagues=defaultdict(dict)
    for k,v in json.loads(raw).items():
        league=k.split("-")[0]
        for r in v["rows"]:
            t=datetime.fromisoformat(r["t"])
            if t.tzinfo is None: raise ValueError("Timezone required")
            h,a,gh,ga=r["h"],r["a"],r["gh"],r["ga"]
            if h==a or min(gh,ga)<0: raise ValueError("Invalid completed score")
            key=(h,a,t)
            row=(h,a,gh,ga,t)
            if key in leagues[league] and leagues[league][key]!=row:
                raise ValueError("Conflicting duplicate result")
            leagues[league][key]=row
    return {k:sorted(v.values(),key=lambda r:r[4]) for k,v in leagues.items()},digest

def split(rows,start,end):
    return [r for r in rows if r[4]<start-BUFFER],[r for r in rows if start<=r[4]<end]

def score_metrics(q,h,a):
    q=np.asarray(q,dtype=float)
    if q.shape!=(GRID,GRID) or not np.isfinite(q).all() or np.any(q<0) or not np.isclose(q.sum(),1.,atol=1e-10):
        raise ValueError("Invalid score matrix")
    if not(0<=h<GRID and 0<=a<GRID):
        raise ValueError("Observed score outside grid; extend study support first")
    g=np.bincount(GIDX.ravel(),weights=q.ravel(),minlength=8)
    y=np.eye(8)[min(h+a,7)]
    return {
        "score_logloss":-math.log(max(1e-15,q[h,a])),
        "goal_logloss":-math.log(max(1e-15,float(g@y))),
        "goal_RPS":float(np.mean((np.cumsum(g-y)[:-1])**2)),
        "goal_Brier":float(np.sum((g-y)**2)),
        "forecast_bucket":g.tolist(),
        "actual_bucket":y.tolist(),
    }

def aggregate(rows):
    if not rows: return {"n":0}
    expected=np.mean([r["forecast_bucket"] for r in rows],axis=0)
    observed=np.mean([r["actual_bucket"] for r in rows],axis=0)
    return {"n":len(rows),**{k:float(np.mean([r[k] for r in rows])) for k in ("score_logloss","goal_logloss","goal_RPS","goal_Brier")},
            "mean_bucket_forecast":expected.tolist(),"observed_bucket_rate":observed.tolist(),
            "bucket_error_pp":(100*(expected-observed)).tolist(),"mean_abs_bucket_error_pp":float(100*np.mean(abs(expected-observed)))}

def study_league(item):
    league,rows=item
    results=[];fits=[];excluded=0
    for month in range(10,13):
        start=datetime(2026,month,1,tzinfo=UTC)
        end=datetime(2026,month+1,1,tzinfo=UTC) if month<12 else END
        train,test=split(rows,start,end)
        if not test:continue
        if len(train)<100:
            excluded+=len(test);continue
        if baseline.XI!=math.log(2)/365:
            raise ValueError("Original baseline configuration changed")
        dc=baseline.fit_dixon_coles(train,start)
        pace=fit_pace(train,start)
        if dc is None or pace is None:
            excluded+=len(test);continue
        bp,c,ok=bp_fit(train,start)
        fits.append({"league":league,"fit_at":start.isoformat(),"train_n":len(train),"train_latest":train[-1][4].isoformat(),"bp_optimizer_success":ok})
        if not ok:
            excluded+=len(test);continue
        for home,away,h,a,t in test:
            if home not in dc["attack"] or away not in dc["attack"] or home not in pace.effects or away not in pace.effects:
                excluded+=1;continue
            lh,la,rho=baseline.lambdas_from_fit(dc,home,away)
            q=np.asarray(grid(lh,la,rho,baseline.tau,n=GRID))
            q=q/q.sum()
            p=np.asarray(conditional_scores(q.tolist(),calibrated_totals(expected_total(pace,home,away))))
            b=bp_dist(*bp(home,away))
            results.append({"month":f"2026-{month:02}",**{k:score_metrics(v,h,a) for k,v in zip(MODELS,(p,q,b))}})
    return results,fits,excluded

def report(path,workers=1):
    leagues,digest=load_archive(path)
    rows=[];fits=[];excluded=0
    items=sorted(leagues.items())
    if workers==1:
        outputs=map(study_league,items)
        for r,f,e in outputs: rows.extend(r);fits.extend(f);excluded+=e
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for r,f,e in pool.map(study_league,items): rows.extend(r);fits.extend(f);excluded+=e
    def summary(part):
        return {k:aggregate([r[k] for r in part]) for k in MODELS}
    return {
       "scope":"aggregate retrospective same-window comparison, not prospective production validation",
       "source_sha256":digest,"source_unique_n":sum(map(len,leagues.values())),
       "test_start":START.isoformat(),"test_end_exclusive":END.isoformat(),
       "pacecal_calibration_cutoff":CALIBRATION_CUTOFF,
       "training":"month start; strictly before month start minus 3 hours; all three share fixtures",
       "fit_cutoffs":fits,"matched_test_n":len(rows),"excluded_test_n":excluded,
       "models":summary(rows),"per_month":{m:summary([r for r in rows if r["month"]==m]) for m in sorted({r["month"] for r in rows})},
       "bucket_labels":[0,1,2,3,4,5,6,"7+"],
       "fusion":{"status":"not_evaluated_or_enabled","reason":"Historical window was previously examined; independent future holdout required before considering any fusion."}
    }

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",type=Path,required=True)
    parser.add_argument("--workers",type=int,choices=[1,2,4],default=1)
    args=parser.parse_args()
    print(json.dumps(report(args.input,args.workers),ensure_ascii=False,indent=2))
