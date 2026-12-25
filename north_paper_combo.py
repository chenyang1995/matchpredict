"""North-only paper observation. Floating SP is not a fixed price.
Same-market groups stay separate. Mixed groups use different matches and
one market per match. No orders/write/network.
Existing 20/80 model remains unchanged; the current snapshot is evaluated
only as a sensitivity scenario, never written back into its first lock.
"""
from datetime import datetime,timedelta,timezone
from collections import defaultdict
from math import isfinite,prod
from itertools import combinations
CST=timezone(timedelta(hours=8))
from official_results import EPOCH,EPOCH_START,active_epoch
VERSION="north-paper-combo-v3-V150"
UNIT=100.
MIN_MATCHES=1000
MAX_CURRENT_AGE=timedelta(minutes=75)
MIN_SNAPSHOT_GAP=timedelta(minutes=10)
MAX_MODEL_AGE=timedelta(hours=12)
MIN_CUTOFF=timedelta(minutes=20)
SP_MOVE_LIMIT=.08
MARKETS=("handicap","goals","score")
NAMES={"handicap":"让球","goals":"进球数","score":"比分"}
LABELS={"3":"胜","1":"平","0":"负"}
def when(s):
    try:
        t=datetime.fromisoformat(s)
        return t.astimezone(CST) if t.tzinfo else None
    except (TypeError,ValueError):return None
def numeric(v):
    try:return float(v) if not isinstance(v,bool) and isfinite(float(v)) else None
    except (TypeError,ValueError,OverflowError):return None
def shares(sp,options):
    if not isinstance(sp,dict) or set(sp)!=set(options):return None
    x={k:numeric(sp[k]) for k in options}
    if any(v is None or v<=0 for v in x.values()):return None
    inv={k:1/v for k,v in x.items()}
    z=sum(inv.values())
    return {k:v/z for k,v in inv.items()},x
def name(m,k):
    return LABELS[k] if m=="handicap" else (str(k)+"球" if m=="goals" and k!="7+" else k+"球" if m=="goals" else k)
def team_key(v):return "".join(v.casefold().split())
def leg_candidates(row,p,board_at,now,options,model_fn):
    if not isinstance(row,dict) or not isinstance(p,dict) or not active_epoch(p):return [],"no_lock"
    if row.get("status")!="selling" or p.get("id")!=row.get("id") or p.get("issue")!=row.get("issue") or p.get("date")!=row.get("date"):return [],"not_selling_or_identity"
    cutoff=when(row.get("cutoff"));captured=when(p.get("captured_at"))
    if cutoff is None or captured is None or captured<when(EPOCH_START) or cutoff!=when(p.get("cutoff")) or cutoff-now<MIN_CUTOFF or captured>=cutoff or captured>board_at:return [],"timing"
    if board_at-captured<MIN_SNAPSHOT_GAP:return [],"need_second_sp_snapshot"
    if now-captured>MAX_MODEL_AGE:return [],"old_model"
    line=row.get("line")
    if type(line) is not int or p.get("pre_match_line")!=line:return [],"missing_or_changed_line"
    if p.get("version")!="bd-dc20-sp80-v1":return [],"model_version"
    lr=row.get("research_lineup_revision");plr=p.get("research_lineup_revision")
    if lr!=plr:return [],"lineup_changed_recompute_required"

    rates=p.get("rates")
    if not isinstance(rates,list) or len(rates)!=3 or not all(numeric(x)is not None for x in rates):return [],"no_model"
    if not all(0<float(x)<=6 for x in rates[:2]) or not -.5<=float(rates[2])<=.5:return [],"invalid_model"
    if not all(isinstance(row.get(k),str) and row[k] for k in ("home","away","id","date")):return [],"identity"
    modeled=model_fn(*map(float,rates),line)
    pure_direction=model_fn(*map(float,rates),0).get("handicap",{})
    first_strength=sorted(pure_direction.values(),reverse=True)
    strength_gap=(first_strength[0]-first_strength[1]) if len(first_strength)==3 else 0
    team_gap=abs(float(rates[0])-float(rates[1]))
    out=[];reasons=[]
    for m in MARKETS:
        opts=options[m]
        locked=(p.get("markets")or{}).get(m,{})
        current=(row.get("markets")or{}).get(m,{})
        observed=when(current.get("observed_at"));locked_at=when(locked.get("sp_observed_at"))
        if observed is None or locked_at is None or not when(EPOCH_START)<=locked_at<=captured<=observed<=board_at<=now or cutoff<=observed or now-observed>MAX_CURRENT_AGE:continue
        if locked.get("kind")!="dc20_market80" or current.get("status")!="selling" or current.get("winning") or current.get("draw_sp"):continue
        old=shares(locked.get("ref_sp"),opts);cur=shares(current.get("ref_sp"),opts)
        if old is None or cur is None:continue
        oldq,_=old;newq,sp=cur
        md=modeled.get(m,{})
        if set(md)!=set(opts) or abs(sum(md.values())-1)>1e-6:continue
        frozen=locked.get("p")
        if not isinstance(frozen,dict) or set(frozen)!=set(opts) or any(numeric(frozen[k])is None or abs(float(frozen[k])/100-(.2*md[k]+.8*oldq[k]))>.000061 for k in opts):continue
        drift=max(abs(oldq[k]-newq[k])for k in opts)
        if drift>SP_MOVE_LIMIT:
            reasons.append("market_unstable");continue
        # Keep initial model/market disagreement visible, rather than forcing one.
        if max(opts,key=md.get)!=max(opts,key=newq.get):
            reasons.append("model_market_disagree");continue
        # CURRENT independent observation with same 20/80 structure, not a rewrite of lock.
        blend={k:.2*md[k]+.8*newq[k] for k in opts}
        ranked=sorted(opts,key=lambda k:-blend[k])
        # Route choice follows the evidence of each dimension; no motivation or
        # lineup evidence is assumed from a short historical result sequence.
        if m=="handicap":
            if line==0 and strength_gap>=.12 and first_strength[0]>=.48:
                route,reason="A","让球为0，基础方向领先且两次SP相对稳定"
            elif line!=0 and team_gap>=.8 and strength_gap>=.20 and blend[ranked[0]]>=.45 and blend[ranked[0]]-blend[ranked[1]]>=.10:
                route,reason="C","基础实力差距明显，让球模型与稳定即时SP同向"
            else:continue
        elif m=="goals":
            j=max(range(len(opts)-1),key=lambda j:blend[opts[j]]+blend[opts[j+1]])
            jmarket=max(range(len(opts)-1),key=lambda j:newq[opts[j]]+newq[opts[j+1]])
            if j!=jmarket or blend[opts[j]]+blend[opts[j+1]]<.50 or md[opts[j]]+md[opts[j+1]]<.45:continue
            route,reason="B","相邻总球分布集中且与即时SP区间一致；未核实战意不作为依据"
        else:
            if sum(blend[k]for k in ranked[:3])<.30 or sum(md[k]for k in ranked[:3])<.30:continue
            route,reason="D","比分前三相对集中；仍为低概率纸面观察"

        widths=(1,3) if m=="score" else (1,2)
        for n in widths:
            selected=ranked[:n]
            if m=="goals" and n==2:
                j=max(range(len(opts)-1),key=lambda j:blend[opts[j]]+blend[opts[j+1]])
                selected=opts[j:j+2]
            g=sum(blend[k]*sp[k]for k in selected)/n
            # 10% adverse SP move plus market-shrunk model probability. This is a
            # stress scenario only and not actual award or calibrated expected return.
            stress=sum((blend[k]+newq[k])/2*sp[k]*.90 for k in selected)/n
            out.append({"fixture_id":row["id"],"day":row["date"],"issue":row["issue"],
              "home":row["home"],"away":row["away"],"no":row.get("no"),"cutoff":row["cutoff"],
              "captured_at":captured.isoformat(),"snapshot_at":observed.isoformat(),"market":m,
              "market_name":NAMES[m],"lineup_status":"已核实" if lr else "未核实·市场观察", "route":route,"route_reason":reason,"line":line if m=="handicap" else None,
              "selections":selected,"selection_labels":[name(m,k)for k in selected],"width":n,
              "current_sp":[sp[k]for k in selected],"preclose_sp":{k:current.get("preclose_sp",{}).get(k) for k in selected},"model_coverage":sum(blend[k]for k in selected),
              "market_coverage":sum(newq[k]for k in selected),"market_move_pp":round(drift*100,2),
              "scenario_factor":g,"stress_factor":stress})
    return out,("eligible_observation" if out else reasons[0] if reasons else "incomplete_market")
def report(board,history,now,options,model_fn,audit=None):
    result={"research_epoch":EPOCH,"epoch_started_at":EPOCH_START,"version":VERSION,"at":now.isoformat(),"state":"research_only","minimum_matches":MIN_MATCHES,
            "validated_matches":max((int(v.get("independent_fixtures",0))for v in (audit or {}).values()),default=0),"audit":audit or {},"stake":UNIT,"groups":[],"independent_observations":[],"rejections":{},
            "reason":"未取得1000场真实独立赛前记录，暂不作正式推荐"}
    at=when(board.get("updated_at"))
    if not active_epoch(board) or not active_epoch(history) or board.get("has_errors") is not False or at is None or at>now or now-at>MAX_CURRENT_AGE:
        result.update(state="stale",reason="北单数据或即时SP未确认实时同步，暂停组合筛选");return result
    fixtures=history.get("fixtures",{});preds=history.get("predictions",{});revs=history.get("prediction_revisions",{})
    groups=defaultdict(list);reject=defaultdict(int)
    for uid,row in fixtures.items():
        if row.get("status")!="selling":continue
        revised=revs.get(uid) if isinstance(revs,dict) else None
        lock=revised if isinstance(revised,dict) and (revised.get("rescored_after_model") or revised.get("rescored_after_lineup")) else preds.get(uid)
        legs,r=leg_candidates(row,lock,at,now,options,model_fn)
        if not legs:reject[r]+=1;continue
        for l in legs:groups[(l["day"],l["issue"],l["market"])].append(l)
    result["rejections"]=dict(reject)
    # Different markets never multiplied into an official-style group. At most one
    # per-fixture dimension observation, chosen by relative model-vs-market support.
    byfixture={}
    for legs in groups.values():
        for l in legs:
            key=l["fixture_id"];rating=(l["model_coverage"]-l["market_coverage"],-l["market_move_pp"],-l["width"])
            if key not in byfixture or rating>byfixture[key][0]:byfixture[key]=(rating,l)
    # Limit visible independent observations to 10 per day; no combined ticket.
    days=defaultdict(list)
    for rating,l in byfixture.values():days[l["day"]].append((rating,l))
    for day,rows in sorted(days.items()):
        result["independent_observations"].extend(l for _,l in sorted(rows,key=lambda x:x[0],reverse=True)[:10])
    for (day,issue,m),legs in sorted(groups.items()):
        # One best paper option per fixture; bounded list, never cross-market.
        best={}
        for l in legs:
            k=l["fixture_id"]
            if k not in best or (l["model_coverage"],l["stress_factor"])>(best[k]["model_coverage"],best[k]["stress_factor"]):best[k]=l
        shortlist=sorted(best.values(),key=lambda x:(-x["model_coverage"],-x["stress_factor"],x["fixture_id"]))[:18]
        for size in (2,3):
            valid=[]
            for g in combinations(shortlist,size):
                teams=[team_key(t)for l in g for t in (l["home"],l["away"])]
                if len(teams)!=len(set(teams)):continue
                # 65% factor ONCE per group in the current experimental ledger convention.
                # Group payout remains uncertain until published official final SP.
                model=.65*prod(l["scenario_factor"]for l in g)
                stress=.65*prod(l["stress_factor"]for l in g)
                if model<=1 or stress<=1:continue
                valid.append((stress,model,prod(l["model_coverage"]for l in g),g))
            if valid:
                stress,model,cover,legs=max(valid,key=lambda x:(x[2],x[0],x[1]))
                result["groups"].append({"day":day,"issue":issue,"market":m,"market_name":NAMES[m],
                    "size":size,"legs":list(legs),"stake":UNIT,"research_only":True,
                    "floating_sp":True,"hypothetical_sp_net":round(UNIT*(model-1),2),
                    "adverse_sp_net":round(UNIT*(stress-1),2),"illustrative_cover":round(100*cover,2),
                    "score":round(100*(stress**(1/size)-1),3)})
    featured=defaultdict(list)
    for g in result["groups"]:
        g["featured"]=False;featured[(g["day"],g["issue"])].append(g)
    for _,groups in featured.items():
        used=set();count=0
        for g in sorted(groups,key=lambda g:(-g["illustrative_cover"],g["size"],-g["score"],g["market"])):
            ids={l["fixture_id"]for l in g["legs"]}
            if used&ids:continue
            g["featured"]=True;used.update(ids);count+=1
            if count>=3:break
    # Mixed paper groups: different fixtures, one market each, cap by the lowest market.
    mixed_pool=[]
    seen=set()
    for row in result["independent_observations"]:
        if row["fixture_id"] in seen:continue
        seen.add(row["fixture_id"]);mixed_pool.append(row)
    mixed_pool=sorted(mixed_pool,key=lambda l:(-l["model_coverage"],-l["stress_factor"],l["fixture_id"]))[:12]
    for size in (2,3):
        valid=[]
        for g in combinations(mixed_pool,size):
            if len({l["market"] for l in g})<2:continue
            if size> (3 if any(l["market"]=="score" for l in g) else 6 if any(l["market"]=="goals" for l in g) else 14):continue
            teams=[team_key(t) for l in g for t in (l["home"],l["away"])]
            if len(teams)!=len(set(teams)):continue
            model=.65*prod(l["scenario_factor"] for l in g)
            stress=.65*prod(l["stress_factor"] for l in g)
            if model<=1 or stress<=1:continue
            valid.append((stress,model,prod(l["model_coverage"] for l in g),g))
        if valid:
            stress,model,cover,legs=max(valid,key=lambda x:(x[2],x[0],x[1]))
            day=legs[0]["day"];issue=legs[0]["issue"]
            result["groups"].append({"day":day,"issue":issue,"market":"mixed","market_name":"混买","size":size,"legs":list(legs),"stake":UNIT,"research_only":True,"floating_sp":True,"featured":False,"hypothetical_sp_net":round(UNIT*(model-1),2),"adverse_sp_net":round(UNIT*(stress-1),2),"illustrative_cover":round(100*cover,2),"score":round(100*(stress**(1/size)-1),3)})
    if not result["groups"]:
        result.update(state="empty",reason="暂没有同时满足北单SP时点、稳定性、模型一致性及研究情景的跨场组合")
    return result
