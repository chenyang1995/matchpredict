"""Separate pre-match refresh guard for paper combinations.
Never modifies production direction locks; no network access in this module.
The optional profile_loader is supplied only by an explicitly authorized
private runner. Unknown or changed required data invalidates old observations.
"""
import hashlib,json
from datetime import datetime,timedelta,timezone
from math import isfinite
CST=timezone(timedelta(hours=8))
MAX_PROFILE_AGE=timedelta(hours=6)

def digest(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,default=str).encode()).hexdigest()[:24]

def lineup_revision(row):
    # Only acknowledge a complete, actual two-team starting XI, not a partial list.
    teams={}
    for block in row.get("_lineups") or []:
        tid=(block.get("team")or{}).get("id")
        players=[]
        for player in block.get("startXI") or []:
            info=player.get("player")or{}
            if info.get("id") is not None:players.append((str(info["id"]),str(info.get("pos")or"")))
        if tid is not None and len(players)==11 and len({i for i,_ in players})==11:teams[str(tid)]=sorted(players)
    return digest(teams) if len(teams)==2 else None

def inputs(row):
    # Market/strength refresh can reuse unchanged current profiles, but changes
    # to confirmed lineup, known absences, motivation or environment cannot.
    profile_key=digest({"lineup":lineup_revision(row), "needs":row.get("_needs"),
      "missing":row.get("_missing"),"harsh":row.get("_harsh"),"injury":row.get("injury"),
      "profiles":row.get("_profiles")})
    # Hash actual derived inputs, never raw quote vectors.
    from api_market_adapter import summarize
    evidence=row.get("external_market_evidence") or summarize((row.get("book_odds") or {}).get("books",[]),"authorized-private-record-v1")
    if evidence:
        evidence={k:evidence.get(k) for k in ("schema","source","source_count","probabilities","spread","provider_snapshot_at","timestamp_kind")}
    quote_key=digest({"direction_method":"external_independent_devig_median_v2","odds":row.get("odds"),"opening":row.get("_opening"),
      "books":evidence,"model_points":row.get("model_points"),"kickoff":row.get("kickoff"), "cutoff":row.get("cutoff"), "official_match_id":row.get("official_match_id"), "quote_at":row.get("quote_at"),
      "profile_key":profile_key})
    return {"profile_key":profile_key,"input_revision":quote_key,"lineup_revision":lineup_revision(row)}

def dt(s):
    try:
        t=datetime.fromisoformat(s)
        return t.astimezone(CST) if t.tzinfo else t.replace(tzinfo=CST)
    except (TypeError,ValueError):return None

def refresh(row,prior,now,forecast,profile_loader=None):
    """Return a new independent observation or explicit invalid state.
    Prior profiles may be reused only within their age and same data signature.
    If a lineup/change is detected and no current profile is available, abstain.
    """
    meta=inputs(row);base=row.get("model_points")
    invalid={**meta,"available":False,"forecast_at":now.isoformat()}
    if not isinstance(base,dict) or not all(isinstance(base.get(k),(int,float)) and isfinite(base[k]) for k in ("主胜","平","客胜")) or sum(base.values())<=0:
        return {**invalid,"reason":"当前基础模型概率不完整"}
    kick=dt(row.get("kickoff"))
    if kick is None or now>=kick:return {**invalid,"reason":"已开赛或时间缺失"}
    profile_time=dt((prior or {}).get("at"))
    profiles=None
    if prior and prior.get("research_profile_key")==meta["profile_key"] and profile_time and profile_time<=now and now-profile_time<=MAX_PROFILE_AGE:
        profiles=prior.get("profiles")
    # A previously captured model cannot be used silently once its inputs changed.
    if not profiles and profile_loader:
        try:
            profiles=profile_loader()
            if profiles:profile_time=now
        except (ValueError,TypeError,KeyError,OSError,TimeoutError):
            profiles=None
    if not isinstance(profiles,list) or len(profiles)!=2 or not all(isinstance(p,dict) for p in profiles):
        return {**invalid,"reason":"赛前资料有变化或未核实，等待最新完整模型"}
    if meta["lineup_revision"] is not None and not all(p.get("confirmed") for p in profiles):
        return {**invalid,"reason":"首发已变化，当前模型尚未核实双方阵容"}
    try:
        vector=[float(base[k]) for k in ("主胜","平","客胜")];tot=sum(vector)
        q=forecast([x/tot for x in vector],row,profiles)
        prob=q.get("prob")
        if not isinstance(prob,list) or len(prob)!=3 or any(not isfinite(float(x))or x<0 for x in prob) or abs(sum(prob)-1)>1e-5:
            return {**invalid,"reason":"最新方向概率无效"}
        # Return only derived summary and fingerprints, not raw lineups/profiles.
        return {**meta,"available":True,"forecast_at":now.isoformat(),"profile_at":profile_time.isoformat(),
                  "points":{k:100*float(v)for k,v in zip(("主胜","平","客胜"),prob)},
                  "missing":q.get("missing",[]),"tags":q.get("tags",[]),"profile_confirmed":all(p.get("confirmed")for p in profiles)}
    except (ValueError,TypeError,KeyError,ZeroDivisionError):
        return {**invalid,"reason":"最新模型重算失败"}
