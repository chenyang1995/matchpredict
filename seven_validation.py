"""Offline, aggregate-only seven-dimensional validation; no betting or production ranking.
Run: python seven_validation.py data/history.json [--legacy-diagnostic]
The production forecast, decisions and frozen weights are never changed by this module.
"""
import argparse, json, math, random
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from statistics import mean

LABELS = ("主胜", "平", "客胜")
WEIGHTS = {"实力": .25, "机会": .20, "阵容": .15, "市场": .15, "战意": .10, "状态": .10, "环境": .05}
SCHEMA = "seven-shadow-v1"
CST = timezone(timedelta(hours=8))
EPS = 1e-12

def time(s):
    try:
        d = datetime.fromisoformat(s)
        return d.replace(tzinfo=CST) if d.tzinfo is None else d.astimezone(CST)
    except (ValueError, TypeError):
        return None

def vector(p):
    if not isinstance(p, (tuple,list)) or len(p) != 3:
        raise ValueError("invalid probability vector")
    if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v < 0 for v in p):
        raise ValueError("invalid probability value")
    t = sum(p)
    if t <= 0 or abs(t-1)>1e-5:
        raise ValueError("not normalized")
    return [v/t for v in p]

def argmax(p):
    m=max(p)
    winners=[i for i,x in enumerate(p) if abs(x-m)<1e-10]
    return winners[0] if len(winners)==1 else None

def metrics(pairs):
    if not pairs: return {"n":0,"hit":None,"log_loss":None,"brier":None,"rps":None}
    scores=[]
    for p,y in pairs:
        p=vector(p)
        scores.append((argmax(p)==y, -math.log(max(p[y],EPS)),
          sum((v-(i==y))**2 for i,v in enumerate(p)),
          ((p[0]-(y==0))**2+(p[0]+p[1]-(y<=1))**2)/2))
    return {"n":len(scores),"hit":mean(s[0] for s in scores),"log_loss":mean(s[1] for s in scores),
      "brier":mean(s[2] for s in scores),"rps":mean(s[3] for s in scores)}

def feature_set(features):
    if not isinstance(features,dict) or features.get("schema")!=SCHEMA:
        raise ValueError("no exact component snapshot")
    weights=features.get("weights")
    if weights != WEIGHTS: raise ValueError("different frozen weights")
    raw=features.get("vectors")
    if not isinstance(raw,dict) or "实力" not in raw or set(raw)-set(WEIGHTS):
        raise ValueError("invalid component set")
    if set(features.get("observed", []))!=set(raw):
        raise ValueError("observed dimensions mismatch")
    return {k:vector(v) for k,v in raw.items()}

def coverage(parts):
    return sum(WEIGHTS[k] for k in parts)

def shifted_weights(name,delta,weights=WEIGHTS):
    """One dimension +/-3/5 pp, others proportionally adjusted to sum to one."""
    w=weights[name]+delta
    if not 0<=w<1: raise ValueError("weight outside simplex")
    return {k:(w if k==name else v*(1-w)/(1-weights[name])) for k,v in weights.items()}

def combine(parts,weights=WEIGHTS,missing_policy="baseline"):
    # 'baseline' exactly reproduces historical calculation; 'observed' is experimental.
    if set(weights)!=set(WEIGHTS) or any(not math.isfinite(w) or w<0 for w in weights.values()) or abs(sum(weights.values())-1)>1e-8:
        raise ValueError("weights outside simplex")
    base=parts["实力"]
    if missing_policy=="baseline":
        return vector([sum(w*parts.get(k,base)[i] for k,w in weights.items()) for i in range(3)])
    if missing_policy!="observed":raise ValueError("unknown missing policy")
    mass=sum(weights[k] for k in parts)
    if mass<=0:raise ValueError("no observed weight")
    return vector([sum(weights[k]*v[i] for k,v in parts.items())/mass for i in range(3)])

def tv(p,q):
    return .5*sum(abs(x-y) for x,y in zip(p,q))

def kl(p,q):
    return sum(x*math.log(max(x,EPS)/max(y,EPS)) for x,y in zip(p,q) if x)

def perturbations(parts):
    p=combine(parts); tests={}
    for k in WEIGHTS:
        # Absent evidence cannot be a tested dimension; do not fabricate values.
        if k not in parts:continue
        for delta in (-.05,-.03,.03,.05):
            q=combine(parts,shifted_weights(k,delta))
            tests[(k,delta)]=(q,argmax(q)!=argmax(p),tv(p,q))
        # This is component sensitivity, not causal removal of the common strength input.
        q=combine(parts,shifted_weights(k,-WEIGHTS[k]))
        tests[(k,"ablate")]=(q,argmax(q)!=argmax(p),tv(p,q))
    return tests

def temperature(p,t):
    if not math.isfinite(t) or t<=0:raise ValueError("invalid temperature")
    vals=[math.log(max(x,EPS))/t for x in vector(p)]
    m=max(vals); xs=[math.exp(x-m) for x in vals]
    return [x/sum(xs) for x in xs]

def fit_temp(pairs):
    if not pairs:raise ValueError("empty calibration sample")
    grid=[.5+i*.05 for i in range(51)]
    return min(grid,key=lambda t:(metrics([(temperature(p,t),y) for p,y in pairs])["log_loss"],abs(t-1)))

def multiclass_fit(pairs,kind,steps=350,rate=.12,l2=.02):
    """Regularized multiclass logistic calibration: raw probabilities or log-probs (Dirichlet).
    Fit on calibration data only. Fixed optimizer; holdout never used for tuning.
    """
    if not pairs:raise ValueError("empty calibration sample")
    if kind not in ("logistic","dirichlet"):raise ValueError("unknown calibration kind")
    def feature(p):
        p=vector(p)
        return [1.0]+([math.log(max(x,EPS)) for x in p] if kind=="dirichlet" else p)
    w=[[0.]*4 for _ in range(3)]
    prior=[[0.]*4 for _ in range(3)]
    # Dirichlet starts with the identity transfer, preserving an honest baseline.
    if kind=="dirichlet":
        for j in range(3):prior[j][j+1]=w[j][j+1]=1.
    def apply(p):
        x=feature(p);v=[sum(a*b for a,b in zip(row,x)) for row in w]
        m=max(v);v=[math.exp(a-m) for a in v];return [a/sum(v) for a in v]
    features=[(feature(p),y) for p,y in pairs]
    for _ in range(steps):
        g=[[0.]*4 for _ in range(3)]
        for x,y in features:
            v=[sum(a*b for a,b in zip(row,x)) for row in w]
            m=max(v);v=[math.exp(a-m) for a in v];v=[a/sum(v) for a in v]
            for j in range(3):
                for d in range(4):g[j][d]+=(v[j]-(j==y))*x[d]
        for j in range(3):
            for d in range(4):w[j][d]-=rate*(g[j][d]/len(features)+l2*(w[j][d]-prior[j][d]))
    return apply

def records(history,legacy=False,require_components=False):
    """One pre-cutoff, pre-kickoff locked forecast per fixture, earliest valid snapshot.
    Legacy historical results require opt-in and never qualify for formal validation.
    """
    rows=history.get("comparison",[])+history.get("comparison_revisions",[])
    valid={};rejected=Counter()
    for r in sorted(rows,key=lambda r:time(r.get("at")) or datetime.max.replace(tzinfo=CST)):
        y=r.get("result");at=time(r.get("at"));kick=time(r.get("kickoff"));cut=time(r.get("cutoff"));fid=r.get("api_fixture_id")
        if not fid or not at or not kick or at>=kick or (cut and at>=cut):
            rejected["invalid_timestamp_or_fixture"]+=1;continue
        if r.get("void") or y not in LABELS:
            rejected["unsettled_or_void"]+=1;continue
        if not legacy:
            from official_results import official_url
            lock,quote,sale,forecast,confirmed=(time(r.get(k)) for k in ("locked_at","quote_at","sale_source_at","forecast_at","confirmed_at"))
            epoch=time(r.get("epoch_started_at"))
            if (not all((cut,lock,quote,sale,forecast,confirmed,epoch)) or not r.get("official_match_id")
                or not r.get("forecast_revision") or r.get("forecast_version")!=150
                or not r.get("research_epoch") or not r.get("official_issue")
                or r.get("official_confirmation") is not True or r.get("sale_verified") is not True
                or not official_url(r.get("result_source"),"sporttery.cn")
                or r.get("market_direction_source")!="external_independent_devig_median_v2"
                or not (epoch<=min(quote,sale,forecast,at)<=max(quote,sale,forecast,at)<=lock<cut<=kick<confirmed)
                or lock-min(quote,sale,forecast,at)>timedelta(minutes=15)):
                rejected["not_officially_verified_current_spec"]+=1;continue
        try:p=vector(r.get("new"))
        except ValueError:rejected["invalid_probability"]+=1;continue
        if require_components:
            try:
                parts=feature_set(r.get("validation_features"))
                if tv(combine(parts),p)>1e-6: raise ValueError("reconstruction mismatch")
            except ValueError:rejected["no_exact_components"]+=1;continue
        if fid in valid:rejected["duplicate_fixture"]+=1;continue
        valid[fid]=(r,p,LABELS.index(y),kick)
    return sorted(valid.values(),key=lambda x:x[3]),dict(rejected)

def chronological_groups(rows):
    groups=defaultdict(list)
    for r in rows:groups[r[3].date()].append(r)
    return [groups[k] for k in sorted(groups)]

def grouped_split(rows):
    # Group by kickoff date; no date can cross train/calibration/holdout.
    if len(rows)<1000:return None
    g=chronological_groups(rows)
    train=[];cal=[];test=[]
    for day in g:
        if len(train)<.6*len(rows):train.extend(day)
        elif len(cal)<.2*len(rows):cal.extend(day)
        else:test.extend(day)
    if min(len(train),len(cal),len(test))<200:return None
    return train,cal,test

def calibration_experiment(rows,legacy=False):
    raw=[(p,y) for _,p,y,_ in rows]
    fixed={str(t):metrics([(temperature(p,t),y) for p,y in raw]) for t in (.8,1.,1.2,1.5,2.)}
    split=None if legacy else grouped_split(rows)
    out={"status":"insufficient_verified_history" if not split else "heldout_experiment","fixed_temperature_diagnostic":fixed,"formal":None,
      "note":"Fixed temperatures are descriptive diagnostics, not chosen standards. No production threshold."}
    if split:
        tr,ca,te=split;cp=[(p,y) for _,p,y,_ in ca];tp=[(p,y) for _,p,y,_ in te];t=fit_temp(cp)
        methods={"raw":lambda p:p,"temperature":lambda p:temperature(p,t),
                 "multinomial":multiclass_fit(cp,"logistic"),"dirichlet":multiclass_fit(cp,"dirichlet")}
        out["formal"]={"reserved_initial":len(tr),"calibration":len(ca),"untouched_test":len(te),"temperature":t,
            "metrics":{k:metrics([(f(p),y) for p,y in tp]) for k,f in methods.items()}}
    return out

def paired_bootstrap(rows,reps=1000):
    # Grouped resampling by match day. With <4 distinct days, interval too fragile.
    groups=chronological_groups(rows)
    if len(groups)<4:return None
    rng=random.Random(20261226);diff=[]
    for _ in range(reps):
        sample=[x for _ in groups for x in rng.choice(groups)]
        d=[-math.log(max(p[y],EPS))+math.log(max(vector(r["old"])[y],EPS)) for r,p,y,_ in sample]
        diff.append(mean(d))
    diff.sort()
    return [diff[int(.025*reps)],diff[min(reps-1,int(.975*reps))]]

def rolling(rows,window=50):
    if len(rows)<2*window:return {"status":"insufficient","window":window,"windows":[]}
    # Complete date groups; nonoverlapping windows avoid counting same event twice.
    batches=[];chunk=[]
    for day in chronological_groups(rows):
        chunk.extend(day)
        if len(chunk)>=window:batches.append(chunk);chunk=[]
    scores=[metrics([(p,y) for _,p,y,_ in g]) for g in batches]
    b=[s["brier"] for s in scores];m=mean(b) if b else 0
    walk=[];previous=[]
    for batch in batches:
        if len(previous)>=200:
            t=fit_temp([(p,y) for _,p,y,_ in previous])
            walk.append({"n":len(batch),"fit_n":len(previous),"temperature":t,
                "raw":metrics([(p,y) for _,p,y,_ in batch]),
                "calibrated":metrics([(temperature(p,t),y) for _,p,y,_ in batch])})
        previous.extend(batch)
    return {"status":"descriptive","window":window,"windows":scores,"walk_forward":walk,
            "brier_relative_range":(max(b)-min(b))/m if len(b)>1 and m else None}

def study(history,legacy=False):
    rows,rejected=records(history,legacy);baseline=[(p,y) for _,p,y,_ in rows]
    paired=[];components=[]
    for r,p,y,kick in rows:
        try:vector(r.get("old"));paired.append((r,p,y,kick))
        except ValueError:pass
    exact_rows,component_rejected=records(history,legacy,require_components=True)
    complete_rows=[]
    for r,p,y,kick in exact_rows:
        parts=feature_set(r["validation_features"])
        components.append((r,p,y,parts))
        status=r["validation_features"].get("coverage_status",{})
        if all(status.get(k) in ("observed","known_neutral") for k in WEIGHTS):
            complete_rows.append((r,p,y,kick))
    comparisons=defaultdict(list);diag=defaultdict(list);market=[];sports=[];market_ref=[];quality=Counter()
    for r,p,y,parts in components:
        statuses=r["validation_features"].get("coverage_status",{})
        verified_mass=sum(WEIGHTS[k] for k in WEIGHTS if statuses.get(k) in ("observed","known_neutral"))
        quality[round(100*verified_mass)]+=1
        for (name,delta),(q,flip,distance) in perturbations(parts).items():
            key=str(name)+":"+str(delta)
            comparisons[key].append((p,q,y))
            diag[key].append((flip,distance))
        q=combine(parts,missing_policy="observed")
        comparisons["observed_only"].append((p,q,y));diag["observed_only"].append((argmax(q)!=argmax(p),tv(p,q)))
        f=r["validation_features"]
        try:
            q=vector(f.get("market_reference"))
            if "市场" in parts:
                independent=combine(parts,shifted_weights("市场",-WEIGHTS["市场"]))
                sports.append((independent,y));market_ref.append((q,y));market.append((p,y))
        except ValueError:pass
    sensitivity={k:{"n":len(v),"baseline":metrics([(p,y) for p,q,y in v]),"candidate":metrics([(q,y) for p,q,y in v]),
      "direction_flip_fraction":mean(x[0] for x in diag[k]),"mean_total_variation":mean(x[1] for x in diag[k])} for k,v in comparisons.items()}
    distance=[tv(p,q) for (p,y),(q,_) in zip(sports,market_ref)]
    gap_groups=defaultdict(list)
    for _,p,y,_ in rows:
        gap=sorted(p,reverse=True)[0]-sorted(p,reverse=True)[1]
        # Predetermined broad descriptive bands, not a qualification or target.
        gap_groups[int(min(.999999,gap)*5)].append((p,y))
    return {"schema":"seven-validation-report-v1","research_only":True,"legacy_diagnostic":legacy,
      "verified_count":0 if legacy else len(rows),"eligible_count":len(rows),"rejected":rejected,
      "exact_component_count":len(components),"component_rejected":component_rejected,
      "fully_observed_component_count":len(complete_rows),"verified_coverage_histogram":dict(quality),
      "raw_seven":metrics(baseline),"legacy_pair":{"old":metrics([(vector(r["old"]),y) for r,p,y,_ in paired]),"seven":metrics([(p,y) for _,p,y,_ in paired]),
      "day_grouped_logloss_difference_ci":paired_bootstrap(paired) if paired else None},
      "calibration":calibration_experiment(complete_rows if not legacy else rows,legacy),"rolling":rolling(complete_rows),
      "weight_sensitivity":sensitivity,"probability_gap_diagnostic":{str(k):metrics(v) for k,v in sorted(gap_groups.items())},
      "external_market_comparison":{"sports_without_market_component":metrics(sports),
      "independent_market":metrics(market_ref),"seven_same_matches":metrics(market),
      "mean_total_variation":mean(distance) if distance else None,
      "mean_kl_sports_market":mean(kl(p,q) for (p,_),(q,_) in zip(sports,market_ref)) if distance else None},
      "adoption":"not_approved; no direct production change"}

def main():
    p=argparse.ArgumentParser();p.add_argument("history");p.add_argument("--legacy-diagnostic",action="store_true");p.add_argument("--output")
    a=p.parse_args();report=study(json.loads(Path(a.history).read_text()),a.legacy_diagnostic)
    rendered=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)
    if a.output:Path(a.output).write_text(rendered+"\n")
    else:print(rendered)
if __name__=="__main__":main()
