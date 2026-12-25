"""Daily JC cross-fixture observation shortlist. No wagers or automatic stake changes.
Keeps production match models and original recommendations unchanged.
Raw model probabilities are exploratory; a 50/50 market shrink is a **sensitivity
scenario**, not a measured confidence interval or verified positive return.
North is separate: floating SP must not be used as a fixed decimal payout.
"""
from datetime import datetime,timedelta,timezone
from math import isfinite,log,exp,prod
from collections import defaultdict
from mixed_replay import issue_day

CST=timezone(timedelta(hours=8))
VERSION="paper-combo-v2"
STAKE=100.0
MIN_GAMES=1000
MAX_QUOTE_AGE=timedelta(minutes=75)
MIN_TO_KICKOFF=timedelta(minutes=20)
MARKETS=("had","hhad","ttg","crs")
MARKET_NAMES={"had":"胜平负","hhad":"让球","ttg":"进球数","crs":"比分"}
NAMES=("主胜","平","客胜")
LINE_NAMES=("让胜","让平","让负")
MASK={m:1<<i for i,m in enumerate(MARKETS)}
BEAM=4

def when(value):
    try:
        t=datetime.fromisoformat(value)
        return (t if t.tzinfo else t.replace(tzinfo=CST)).astimezone(CST)
    except (ValueError,TypeError):
        return None

def finite(x):
    return isinstance(x,(float,int)) and not isinstance(x,bool) and isfinite(x)

def label(m,i,leg):
    if m=="had":return NAMES[i]
    if m=="hhad":return LINE_NAMES[i]
    if m=="ttg":return f"{i}球" if i<7 else "7+球"
    return leg["labels"][i]

def _three(d):
    if not isinstance(d,dict):return None
    p=[d.get(k) for k in NAMES]
    return p if all(finite(x) and 0<=x<=100 for x in p) else None

def _market_adjacent(fair,selected):
    if len(selected)!=2:return False
    j=max(range(7),key=lambda i:fair[i]+fair[i+1])
    return set(selected)=={j,j+1}

def route(row,m,leg,sel,model,fair,allprob):
    """Only typed current pre-match signals, never outcome or prose-inferred motive.
    A/B/C/D are experiment gates, not proven profitability rules.
    """
    ctx=row.get("research_context")
    if not isinstance(ctx,dict) or ctx.get("started") or ctx.get("danger") is True or "高危升水" in str(ctx.get("move","")):return None
    raw=_three(ctx.get("model_points"));market=_three(ctx.get("market_points"));direction=_three(ctx.get("points"))
    expected=(ctx.get("analysis")or{}).get("expected")
    lam=expected if isinstance(expected,list) and len(expected)==2 and all(finite(x) and x>=0 for x in expected) else None
    needs=ctx.get("research_needs") if isinstance(ctx.get("research_needs"),dict) else {}
    first=sel[0]
    if m=="had":
        if not(raw and market and direction):return None
        order=sorted(range(3),key=lambda i:-direction[i])
        if first!=order[0] or max(range(3),key=raw.__getitem__)!=first or max(range(3),key=market.__getitem__)!=first:return None
        if direction[order[0]]<48 or direction[order[0]]-direction[order[1]]<12:return None
        return ("A","方向证据较明确：实力模型与市场同向，领先次项至少12个百分点")
    if m=="ttg":
        # First establish a reliable adjacent interval independently of the selected width.
        totals=allprob[:2]
        if len(totals)<2 or sum(totals)<.45 or not _market_adjacent(fair,leg["picks"][:2]):return None
        if "must_win" in needs.values() and lam is not None and sum(lam)>=2.4:
            return ("B","赛前保级/积分战意明确，且总球模型与市场区间一致")
        if sum(totals)>=.50:return ("B","总球区间集中且与市场一致；不以未核实战意作依据")
        return None
    if m=="hhad":
        if not raw or not market or lam is None or abs(lam[0]-lam[1])<.8:return None
        winner=0 if lam[0]>lam[1] else 2
        if sorted(raw,reverse=True)[0]-sorted(raw,reverse=True)[1]<20 or max(range(3),key=raw.__getitem__)!=winner or max(range(3),key=market.__getitem__)!=winner:return None
        if len(allprob)<2 or model[0]<.45 or allprob[0]-allprob[1]<.10 or first!=max(range(3),key=fair.__getitem__):return None
        if (ctx.get("analysis")or{}).get("line")!=leg.get("line"):return None
        return ("C","预计攻防差距较大，且让球线模型与市场同向")
    if m=="crs":
        if lam is None or len(allprob)<3 or sum(allprob[:3])<.30:return None
        # Require concentrated score distribution; exact-score market is research only.
        return ("D","比分前三分布相对集中；仍属低概率研究")
    return None

def refresh_legs(row,ctx,now):
    """Rebuild selections from current independent research snapshot and current
    offered pools. Never pair a stale direction lock with current odds."""
    obs=ctx.get("paper_observation")
    if not isinstance(obs,dict) or obs.get("available") is not True or not obs.get("input_revision"):return None
    at=when(obs.get("forecast_at"))
    if at is None or at>now or now-at>MAX_QUOTE_AGE:return None
    analysis=obs.get("analysis") or {};fresh={**ctx,"points":obs.get("points"),"analysis":analysis}
    markets={}
    for m,original in (row.get("markets") or {}).items():
        if not isinstance(original,dict) or m not in MARKETS:continue
        quote=when(original.get("at"))
        if quote is None or abs((quote-at).total_seconds())>900:continue
        leg=dict(original);prices=leg.get("prices")
        if not isinstance(prices,list):continue
        if m=="had":
            p=_three(obs.get("points"))
            if p is None:continue
        elif m=="hhad":
            p=analysis.get("handicap")
            if analysis.get("line")!=leg.get("line"):continue
        elif m=="ttg":p=analysis.get("totals")
        else:
            labels=leg.get("labels")
            scores=analysis.get("scores") or []
            if not isinstance(labels,list):continue
            ranked=[(labels.index(f"{h}:{a}"),prob) for h,a,prob in scores if f"{h}:{a}" in labels and finite(prob)]
            if not ranked:continue
            leg.update(picks=[i for i,_ in ranked[:3]],prob=[v for _,v in ranked[:3]])
            markets[m]=leg;continue
        if not isinstance(p,list) or len(p)!=len(prices) or not all(finite(v) and 0<=v<=100 for v in p):continue
        if m=="ttg":
            j=max(range(7),key=lambda i:p[i]+p[i+1]);order=sorted((j,j+1),key=lambda i:-p[i])
        else:order=sorted(range(len(p)),key=lambda i:-p[i])[:2]
        leg.update(picks=order,prob=[p[i] for i in order]);markets[m]=leg
    return {**row,"markets":markets,"research_context":fresh,"research_observation":obs}

def leg_candidates(row,now):
    """All selections come from the current forecast, never actual outcomes."""
    if not isinstance(row,dict) or row.get("result") or row.get("void") or row.get("started"):return []
    kick=when(row.get("kickoff"))
    cutoff=when((row.get("research_context") or {}).get("cutoff")) if isinstance(row.get("research_context"),dict) else None
    # Explicit sale cutoff required; never substitute unknown cutoff with kickoff.
    if kick is None or cutoff is None or cutoff>kick or cutoff-now<MIN_TO_KICKOFF:return []
    if not all(isinstance(row.get(k),str) and row[k] for k in ("home","away","match_no")):return []
    if row["home"]==row["away"]:return []
    try:day=issue_day(row)
    except (TypeError,ValueError,KeyError):return []
    ident="|".join(row[k] for k in ("kickoff","match_no","home","away"))
    out=[]
    markets=row.get("markets")
    if not isinstance(markets,dict):return []
    for m,leg in markets.items():
        if m not in MARKETS or not isinstance(leg,dict):continue
        if leg.get("combo") is not True or leg.get("snapshot") or leg.get("cached"):continue
        at=when(leg.get("at"))
        if at is None or at>now or now-at>MAX_QUOTE_AGE or at>=cutoff:continue
        prices=leg.get("prices");picks=leg.get("picks");prob=leg.get("prob")
        count={"had":3,"hhad":3,"ttg":8}.get(m,31)
        if not isinstance(prices,list) or len(prices)!=count or not all(finite(x) and x>1 for x in prices):continue
        if not isinstance(picks,list) or not isinstance(prob,list) or len(picks)!=len(prob) or not picks:continue
        if not all(type(i) is int and 0<=i<count for i in picks) or len(picks)!=len(set(picks)):continue
        if not all(finite(p) and 0<=p<=100 for p in prob) or sum(prob)>100.00001:continue
        if m=="crs" and (not isinstance(leg.get("labels"),list) or len(leg["labels"])!=31 or not all(isinstance(x,str) for x in leg["labels"]) or len(set(leg["labels"]))!=31):continue
        if m=="hhad" and (type(leg.get("line")) is not int):continue
        inv=[1/x for x in prices];z=sum(inv);fair=[x/z for x in inv]
        maxwidth=min(len(picks),3 if m=="crs" else 2)
        minwidth=leg.get("min_width",1)
        if type(minwidth) is not int or minwidth<1:continue
        for n in range(minwidth,maxwidth+1):
            sel=picks[:n]
            if m=="ttg" and n==2 and abs(sel[0]-sel[1])!=1:continue
            model=[p/100 for p in prob[:n]]
            market=[fair[i] for i in sel]
            rationale=route(row,m,leg,sel,model,fair,[p/100 for p in prob])
            if rationale is None:continue
            # Equal shares over all mutually exclusive options; prices already fixed decimal.
            gross=sum(p*prices[i] for p,i in zip(model,sel))/n
            stress=sum((p+q)/2*prices[i] for p,q,i in zip(model,market,sel))/n
            # Only shortlist positive model-implied and shrink-scenario results. Never
            # convert this into a recommendation until independent prospective evidence.
            if gross<=1 or stress<=1:continue
            coverage=sum(model)
            out.append(dict(day=day,fixture_id=ident,home=row["home"],away=row["away"],
                match_no=row["match_no"],kickoff=row["kickoff"],at=at.isoformat(),
                market=m,market_name=MARKET_NAMES[m],input_revision=(row.get("research_observation")or{}).get("input_revision"),forecast_at=(row.get("research_observation")or{}).get("forecast_at"),route=rationale[0],route_reason=rationale[1],cutoff=cutoff.isoformat(),line=leg.get("line") if m=="hhad" else None,
                selections=[label(m,i,leg) for i in sel],width=n,model_coverage=coverage,
                selected_prices=[prices[i] for i in sel],raw_probabilities=model,
                model_gross=gross,stress_gross=stress))
    # Keep at most the two best alternatives per market to avoid combinatorial explosion.
    return [l for m in MARKETS for l in sorted((x for x in out if x["market"]==m),
             key=lambda x:(-x["model_coverage"],-x["stress_gross"],x["width"]))[:2]]

def team_key(t):
    return "".join(t.casefold().split())

def group_rank(legs):
    return (sum(log(max(1e-12,x["model_coverage"])) for x in legs),sum(log(x["stress_gross"]) for x in legs),
            tuple((x["fixture_id"],x["market"],x["width"]) for x in legs))

def shortlist(rows,now):
    days=defaultdict(list)
    for row in rows:
        candidates=leg_candidates(row,now)
        if candidates:days[candidates[0]["day"]].append(candidates)
    all_groups=[]
    for day,groups in sorted(days.items()):
        states={(0,0):[[]]}
        for choices in sorted(groups,key=lambda c:c[0]["fixture_id"]):
            # Process a fixture once. Duplicate rows or same teams cannot be repeated in a group.
            next_states={k:list(v) for k,v in states.items()}
            for (size,mask),previous in states.items():
                if size>=5:continue
                for legs in previous:
                    used={x["fixture_id"]for x in legs}
                    teams={team_key(t)for x in legs for t in (x["home"],x["away"])}
                    for l in choices:
                        if l["fixture_id"] in used or any(team_key(t) in teams for t in (l["home"],l["away"])):continue
                        newmask=mask|MASK[l["market"]]
                        if size+1>4 and newmask&MASK["crs"]:continue
                        state=(size+1,newmask);next_states.setdefault(state,[]).append([*legs,l])
            for k,v in next_states.items():
                unique={tuple((l["fixture_id"],l["market"],l["width"])for l in x):x for x in v}
                next_states[k]=sorted(unique.values(),key=group_rank,reverse=True)[:BEAM]
            states=next_states
        for size in (2,3,4,5):
            for kind in ("uniform","mixed"):
                candidates=[legs for (n,mask),v in states.items() if n==size and
                            ((mask.bit_count()>=2)==(kind=="mixed")) for legs in v]
                if not candidates:continue
                legs=max(candidates,key=group_rank)
                eg=prod(x["model_gross"] for x in legs);sg=prod(x["stress_gross"]for x in legs)
                cover=prod(x["model_coverage"]for x in legs)
                all_groups.append(dict(day=day,size=size,kind=kind,legs=legs,
                    stake=STAKE,research_only=True,independence_assumption=True,
                    model_net=round(100*(eg-1),2),stress_net=round(100*(sg-1),2),
                    illustrative_cover=round(100*cover,2),
                    score=round(100*cover,2),
                    per_leg_stress=round(100*(exp(log(sg)/size)-1),3)))
    # Prominently show up to four independent groups. Prefer one reliable
    # 2-, 3-, 4-leg example when available; do not feature 5-leg or fill slots.
    # Shared fixtures disqualify another highlighted group (no stacking).
    by_day=defaultdict(list)
    for g in all_groups:
        g["featured"]=False;by_day[g["day"]].append(g)
    def rank(g):
        return (-g["illustrative_cover"],-g["per_leg_stress"],g["kind"])
    for _,options in by_day.items():
        used=set();selected=[]
        for size in (2,3,4):
            for group in sorted((g for g in options if g["size"]==size),key=rank):
                ids={l["fixture_id"]for l in group["legs"]}
                if used&ids:continue
                group["featured"]=True;used.update(ids);selected.append(group);break
        for group in sorted((g for g in options if g["size"]<=4 and not g["featured"]),key=rank):
            if len(selected)>=4:break
            ids={l["fixture_id"]for l in group["legs"]}
            if used&ids:continue
            group["featured"]=True;used.update(ids);selected.append(group)
    return all_groups

def report(board,now,audit=None):
    """Build a read-only candidate summary; no storage or network calls."""
    source=(board.get("sources") or {}).get("lottery") or {}
    result=dict(version=VERSION,at=now.isoformat(),state="research_only",
                eligible=False,validated_matches=max((int(v.get("independent_fixtures",0))for v in (audit or {}).values()),default=0),minimum_matches=MIN_GAMES,stake=STAKE,audit=audit or {},
                reason="未取得足够真实赛前锁定与样本外收益记录，暂不作正式推荐",groups=[])
    if source.get("ok") is not True or source.get("cached"):
        result["state"]="stale";result["reason"]="体彩数据未确认实时同步，暂不筛选组合";return result
    rows=board.get("mixed_fixtures") or []
    if not isinstance(rows,list):return result
    # Attach only contemporaneous typed context to each immutable fixture.
    context={}
    for group in ("primary","secondary","board"):
        for r in board.get(group,[]) or []:
            if not isinstance(r,dict) or not all(r.get(k) for k in ("kickoff","match_no","home","away")):continue
            context[tuple(r[k] for k in ("kickoff","match_no","home","away"))]=r
    enriched=[]
    for row in rows:
        if not isinstance(row,dict):continue
        k=tuple(row.get(i) for i in ("kickoff","match_no","home","away"))
        ctx=context.get(k)
        if ctx:
            current=refresh_legs(row,ctx,now)
            if current:enriched.append(current)
    groups=shortlist(enriched,now)
    result["groups"]=groups
    if not groups:
        result["state"]="empty";result["reason"]="无符合赛前时效、串关资格和模拟筛选的组合"
    return result
