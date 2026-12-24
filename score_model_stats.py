"""Version-separated same-match score/goal summaries, no retrospective prediction."""
from datetime import datetime,timezone,timedelta
from collections import defaultdict
from math import isfinite
from sale_fresh import valid_lock,strict_time,QUOTE_MAX_AGE
from official_results import normalized_jc
CST=timezone(timedelta(hours=8))
def dt(s):
    try:
        x=datetime.fromisoformat(s)
        return x.astimezone(CST) if x.tzinfo else x.replace(tzinfo=CST)
    except (ValueError,TypeError):return None
def valid(row,at):
    if not valid_lock(row):return False
    when,lock,quote,sale,forecast,cut=(strict_time(v) for v in (at,row.get("locked_at"),row.get("quote_at"),row.get("sale_source_at"),row.get("forecast_at"),row.get("cutoff")))
    return bool(all((when,lock,quote,sale,forecast,cut)) and lock<=when<cut and when-min(quote,sale,forecast)<=QUOTE_MAX_AGE)

def identity(row):
    if not isinstance(row,dict) or not all(row.get(k) for k in ("official_match_id","api_fixture_id","kickoff","match_no","home","away","cutoff")):return None
    return tuple(str(row[k]) for k in ("official_match_id","api_fixture_id","kickoff","match_no","home","away","cutoff"))

def official_outcomes(history,now):
    """Match the very same confirmed event; conflicting results remain unavailable."""
    found={};by_official={};conflicts=set()
    for row in history.get("draws",[]):
        ident=identity(row)
        if not ident or not valid_lock(row) or row.get("settled") is not True:continue
        confirmed=normalized_jc({**row,"issue":row.get("official_issue"),"status":"void" if row.get("void") else "settled"},now)
        if not confirmed:continue
        previous=by_official.setdefault(ident[0],ident)
        if previous!=ident:conflicts.add(ident[0])
        score="void" if confirmed["status"]=="void" else tuple(map(int,confirmed["score"].split(":")))
        if ident in found and found[ident]!=score:conflicts.add(ident[0])
        else:found[ident]=score
    return {k:v for k,v in found.items() if k[0] not in conflicts}

def score_picks(values):
    if not isinstance(values,list) or not 1<=len(values)<=3:return False
    if not all(isinstance(x,(list,tuple)) and len(x)==3 and type(x[0]) is int and type(x[1]) is int and min(x[:2])>=0 and type(x[2]) in (int,float) and isfinite(x[2]) and 0<=x[2]<=100 for x in values):return False
    return len({tuple(x[:2]) for x in values})==len(values)

def compute(history,now=None):
    outcomes=official_outcomes(history,now or datetime.now(CST));out=defaultdict(lambda:defaultdict(lambda:{"hits":0,"settled":0,"pending":0}))
    paired=defaultdict(lambda:{"n":0,"old_hits":0,"new_hits":0})
    seen=set()
    for row in history.get("market_locks",[]):
        ident=identity(row)
        if not ident or not isinstance(row.get("goal"),dict):continue
        g=row["goal"];span=g.get("span");ver=g.get("model_version","legacy-dc")
        if (ident[0],"ttg")in seen or not isinstance(ver,str) or not ver or type(span)is not int or not 0<=span<=6 or not valid(row,g.get("at")):continue
        if g.get("source")!="model":continue
        seen.add((ident[0],"ttg"))
        score=outcomes.get(ident)
        if score=="void":continue
        d=out[ver]["进球区间"]
        if score is None:d["pending"]+=1;continue
        b=min(7,sum(score));hit=span<=b<=span+1;d["settled"]+=1;d["hits"]+=hit
        bs=g.get("baseline_span")
        if ver!="legacy-dc" and type(bs)is int and 0<=bs<=6:
            x=paired["进球区间"];x["n"]+=1;x["old_hits"]+=bs<=b<=bs+1;x["new_hits"]+=hit
    for row in history.get("score_locks",[]):
        ident=identity(row)
        if not ident:continue
        picks=row.get("picks")or[];ver=row.get("model_version","legacy-dc")
        if (ident[0],"crs")in seen or not isinstance(ver,str) or not ver or not score_picks(picks) or not valid(row,row.get("at")):continue
        seen.add((ident[0],"crs"));score=outcomes.get(ident)
        if score=="void":continue
        for k in (1,3):
            if len(picks)<k:continue
            title="比分首选" if k==1 else "比分前三"
            d=out[ver][title]
            if score is None:d["pending"]+=1;continue
            hit=any(tuple(p[:2])==tuple(score)for p in picks[:k]);d["settled"]+=1;d["hits"]+=hit
            old=row.get("baseline_picks")or[]
            if ver!="legacy-dc"and score_picks(old) and len(old)>=k:
                x=paired[title];x["n"]+=1;x["old_hits"]+=any(tuple(p[:2])==tuple(score)for p in old[:k]);x["new_hits"]+=hit
    return {"models":{k:dict(v)for k,v in out.items()},"paired":dict(paired)}
