"""Version-separated same-match score/goal summaries, no retrospective prediction."""
from datetime import datetime,timezone,timedelta
from collections import defaultdict
from mixed_replay import key,result_index
CST=timezone(timedelta(hours=8))
def dt(s):
    try:
        x=datetime.fromisoformat(s)
        return x.astimezone(CST) if x.tzinfo else x.replace(tzinfo=CST)
    except (ValueError,TypeError):return None
def valid(row,at):
    when,kick=dt(at),dt(row.get("kickoff"))
    return when is not None and kick is not None and when<kick
def compute(history):
    outcomes=result_index(history);out=defaultdict(lambda:defaultdict(lambda:{"hits":0,"settled":0,"pending":0}))
    paired=defaultdict(lambda:{"n":0,"old_hits":0,"new_hits":0})
    seen=set()
    for row in history.get("market_locks",[]):
        ident=key(row);g=row.get("goal")or{};span=g.get("span");ver=g.get("model_version","legacy-dc")
        if (ident,"ttg")in seen or type(span)is not int or not 0<=span<=6 or not valid(row,g.get("at")):continue
        if g.get("source")!="model":continue
        seen.add((ident,"ttg"))
        score=outcomes.get(ident)
        if score=="void":continue
        d=out[ver]["进球区间"]
        if score is None:d["pending"]+=1;continue
        b=min(7,sum(score));hit=span<=b<=span+1;d["settled"]+=1;d["hits"]+=hit
        bs=g.get("baseline_span")
        if ver!="legacy-dc" and type(bs)is int and 0<=bs<=6:
            x=paired["进球区间"];x["n"]+=1;x["old_hits"]+=bs<=b<=bs+1;x["new_hits"]+=hit
    for row in history.get("score_locks",[]):
        ident=key(row);picks=row.get("picks")or[];ver=row.get("model_version","legacy-dc")
        if (ident,"crs")in seen or not picks or not valid(row,row.get("at")):continue
        seen.add((ident,"crs"));score=outcomes.get(ident)
        if score=="void":continue
        for k in (1,3):
            if len(picks)<k:continue
            title="比分首选" if k==1 else "比分前三"
            d=out[ver][title]
            if score is None:d["pending"]+=1;continue
            hit=any(tuple(p[:2])==tuple(score)for p in picks[:k]);d["settled"]+=1;d["hits"]+=hit
            old=row.get("baseline_picks")or[]
            if ver!="legacy-dc"and len(old)>=k:
                x=paired[title];x["n"]+=1;x["old_hits"]+=any(tuple(p[:2])==tuple(score)for p in old[:k]);x["new_hits"]+=hit
    return {"models":{k:dict(v)for k,v in out.items()},"paired":dict(paired)}
