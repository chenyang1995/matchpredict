"""PaceCal-DC score/total integration; direction and handicap are unchanged.
Independent total rhythm and conditional score shape, with safe fallback.
Training uses only available prior league results; no network or backfill.
"""
from datetime import datetime,timezone
from math import exp,isfinite
from pacecal_shadow import fit_pace, snapshot, MODEL_ID
from match_analysis import percentages

FIELDS=("scores","totals","low","span","span_pct")
LEGACY_SCORE_SOURCE="legacy-direction-conditioned-dc"
DIRECTION_SOURCE="legacy-direction-model"

def provenance(analysis):
    """Add source labels without rewriting an archived forecast or inferring a new model."""
    if not isinstance(analysis,dict):return analysis
    out=dict(analysis)
    out.setdefault("direction_source",DIRECTION_SOURCE)
    out.setdefault("handicap_source",LEGACY_SCORE_SOURCE)
    out.setdefault("expected_source",LEGACY_SCORE_SOURCE)
    if "expected" in out:out.setdefault("direction_expected",out["expected"])
    if out.get("score_model")==MODEL_ID:
        out["score_total_source"]=MODEL_ID
        out["score_model_status"]="experimental"
        # A missing independent estimate stays missing, never substitute the old direction means.
        out["score_expected"]=out.get("independent_expected")
    elif out.get("score_model"):
        out.setdefault("score_total_source",out["score_model"])
        out.setdefault("score_model_status","unverified")
        out.setdefault("score_expected",None)
    elif out.get("totals") or out.get("scores"):
        out.setdefault("score_total_source",LEGACY_SCORE_SOURCE)
        out.setdefault("score_model_status","legacy")
        out.setdefault("score_expected",out.get("expected"))
    return out

def grid(lh,la,rho,tau,n=24):
    if not all(isinstance(x,(int,float)) and isfinite(x) for x in (lh,la,rho))or not 0<lh<=6 or not 0<la<=6:raise ValueError("invalid base rates")
    def mass(x):
        a=[exp(-x)]
        for i in range(1,n):a.append(a[-1]*x/i)
        return a
    return [[h*a*max(.01,tau(i,j,lh,la,rho)) for j,a in enumerate(mass(la))]for i,h in enumerate(mass(lh))]

def proposal(prematch,home,away,lh,la,rho,kickoff,now,tau,cache=None):
    if not prematch or not prematch.get("same_league") or home is None or away is None:return None
    try:
        kick=datetime.fromisoformat(kickoff) if isinstance(kickoff,str) else kickoff
        if kick.tzinfo is None:kick=kick.replace(tzinfo=now.tzinfo)
        if now>=kick:return None
        rows=prematch.get("hist_games")or[]
        # Repeated fixtures in an imported historical source must never double count.
        rows=list(dict.fromkeys(tuple(r)for r in rows))
        # Cache using complete row content, never a team name or sample count alone.
        key=frozenset(rows)
        fit=cache.get(key) if cache is not None else None
        if fit is None:
            fit=fit_pace(rows,now)
            if cache is not None and fit is not None:cache[key]=fit
        if fit is None:return None
        doc=snapshot(grid(lh,la,rho,tau),fit,home,away,now,kick)
        total=doc["totals"];joint=doc["score_matrix"];span=doc["total_span"][0]
        display_totals=percentages(total)
        return {"scores":[[h,a,round(100*p,1)]for h,a,p in doc["score_top3"]],
            "totals":display_totals,"low":round(sum(display_totals[:3]),1),
            "span":span,"span_pct":round(display_totals[span]+display_totals[span+1],1),
            "score_model":MODEL_ID,"score_model_sample":doc["sample"],
            "score_model_at":doc["locked_at"],"independent_expected":[round(sum(h*v for h,row in enumerate(joint)for v in row),2),
                round(sum(a*v for row in joint for a,v in enumerate(row)),2)]}
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,AttributeError):
        return None

def apply(analysis,new):
    """Only exact-score and total-goals fields change. Preserve the old baseline."""
    if not new:return provenance(analysis)
    if not isinstance(analysis,dict):return analysis
    out=dict(analysis)
    out.setdefault("legacy_score_goals",{k:analysis.get(k)for k in FIELDS})
    out.update({k:new[k]for k in (*FIELDS,"score_model","score_model_sample","score_model_at","independent_expected")})
    return provenance(out)
