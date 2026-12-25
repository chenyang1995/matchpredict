"""Pre-match snapshots and equal-stake lottery simulations."""
from collections import defaultdict
from datetime import date
from math import isfinite
from sale_fresh import forecast_ready, valid_lock, lock_meta, strict_time, QUOTE_MAX_AGE
from research_epoch import META

MARKETS = ("had", "hhad", "ttg", "crs")
LABELS = ("主胜","平","客胜")
STAKE = 100


def key(row):
    return row["kickoff"], row["match_no"], row.get("home"), row.get("away")


def issue_day(row):
    day = date.fromisoformat(row["kickoff"][:10])
    weekday = "一二三四五六日".find(row["match_no"][1:2])
    if weekday >= 0 and (day.weekday() - weekday) % 7 == 1:
        return date.fromordinal(day.toordinal() - 1).isoformat()
    return day.isoformat()


def selection(item, row):
    analysis = row.get("analysis") or {}
    forecasts = {
        "had": [(row.get("points") or {}).get(k) for k in ("主胜","平","客胜")],
        "hhad": analysis.get("handicap"),
        "ttg": (item.get("estimate") or {}).get("totals") if (item.get("estimate") or {}).get("source") == "model" else None,
    }
    choices = {}
    pools = dict(item.get("lottery_pools") or {})
    odds = row.get("odds") or {}
    prices = [odds.get(k) for k in ("home","draw","away")]
    if "had" not in pools and row.get("single") is True and all(isinstance(v,(float,int)) and v>1 for v in prices):
        pools["had"]=dict(prices=prices,single=True,combo=False)
    for market, pool in pools.items():
        if not (pool.get("single") or pool.get("combo")):
            continue
        prices = pool["prices"]
        line = None
        if market == "crs":
            labels = pool.get("labels", [])
            ranked = [(labels.index(f"{h}:{a}"), p) for h,a,p in analysis.get("scores") or []
                      if f"{h}:{a}" in labels]
        else:
            probs = forecasts.get(market)
            if not probs or len(probs)!=len(prices) or not all(isinstance(p,(int,float)) and isfinite(p) and 0<=p<=100 for p in probs) or sum(probs)<=0:
                continue
            order = sorted(range(len(probs)), key=lambda i: (-probs[i],i))[:2]
            if market == "had":
                picks = (row.get("single_pick") or row.get("pick") or [])[:1]
                picks += [n for n in row.get("pick") or [] if n not in picks]
                if picks:
                    order = [LABELS.index(n) for n in picks if n in LABELS][:2]
            if market == "ttg":
                span = item["estimate"].get("span")
                if isinstance(span,int) and 0<=span<7:
                    # The pair follows the displayed adjacent interval.
                    order = sorted([span,span+1], key=lambda i:-probs[i])
            if market == "hhad":
                try:
                    line = int(pool["line"])
                except (ValueError,TypeError,KeyError):
                    continue
                if line != analysis.get("line"):
                    continue
            ranked = [(i,probs[i]) for i in order]
        picks, probabilities = [], []
        for i,p in ranked:
            if not isinstance(prices[i],(int,float)) or not isfinite(prices[i]) or prices[i]<=1:
                break
            picks.append(i)
            probabilities.append(p)
        if picks:
            choices[market] = dict(pool,line=line,picks=picks,prob=probabilities,**({"model_version":analysis.get("score_model","legacy-dc")} if market in ("ttg","crs") else {}))
    return choices


def lock_switch(saved,legs,now):
    for mode in ("single","combo"):
        decisions=saved.setdefault("switches",{}).setdefault(mode,{})
        choices={}
        for m,width in (("ttg",2),("crs",3)) if saved["warn"] else (("had",1),):
            leg=legs.get(m)
            if not leg or not leg.get(mode) or len(leg["picks"])<width:
                continue
            ids=leg["picks"][:width]
            names=leg.get("labels") or (LABELS if m=="had" else [str(i)+"球" for i in range(7)]+["7+球"])
            choices[m]=dict(market=m,leg={**leg,"picks":ids},labels=[names[i] for i in ids],
                            probability=round(sum(leg["prob"][:width]),1),at=now.isoformat())
        for policy,market in (("goalAlt","ttg"),("scoreAlt","crs"),("autoAlt",None)):
            if policy in decisions or not choices:
                continue
            if not saved["warn"]:
                decisions[policy]=choices["had"]
            elif market is None:
                decisions[policy]=max(choices.values(),key=lambda x:x["probability"])
            elif market in choices:
                decisions[policy]=choices[market]


def capture(board, history, now):
    featured = {key(r) for label in ("primary","secondary") for r in board.get(label, [])}
    rows = {key(r):r for label in ("board","secondary","primary") for r in board.get(label, [])}
    line_only = {k for k,r in rows.items() if (r.get("line_fallback") or {}).get("ranked")}
    featured.update(line_only)
    snap = history.setdefault("mixed_replay", [])
    known = {(r["scope"],key(r)):r for r in snap}
    recs = []
    for item in board.get("goal_fixtures", []):
        match = rows.get(key(item), {})
        if not forecast_ready(match,now) or item.get("started") or match.get("started") or item["kickoff"] <= now.strftime("%Y-%m-%d %H:%M"):
            continue
        if match.get("result") or match.get("void") or item.get("void"):
            continue
        legs = selection(item,match)
        legs={m:l for m,l in legs.items() if str(l.get("official_match_id"))==match["official_match_id"] and strict_time(l.get("at")) and strict_time(l["at"])<=now and now-strict_time(l["at"])<=QUOTE_MAX_AGE}
        for leg in legs.values():
            leg.update(lock_meta(match,now))
        recs.append(dict(lock_meta(match,now),kickoff=item["kickoff"], match_no=item["match_no"],
                         home=item["home"],away=item["away"],listed=key(item) in featured,markets=legs))
        for scope in ("open","listed"):
            if scope == "listed" and key(item) not in featured:
                continue
            if scope == "listed" and key(item) in line_only:
                legs = {m:leg for m,leg in legs.items() if m == "hhad"}
            identity = (scope,key(item))
            if identity not in known:
                record = dict(lock_meta(match,now),scope=scope,kickoff=item["kickoff"],match_no=item["match_no"],
                    home=item["home"],away=item["away"],day=issue_day(item),markets={},at=now.isoformat())
                known[identity] = record
                snap.append(record)
            saved = known[identity]
            for market,leg in legs.items():
                saved["markets"].setdefault(market,dict(leg))
                if leg.get("combo") and not saved["markets"][market].get("combo"):
                    saved["markets"][market].setdefault("combo_leg",leg)
                if leg.get("single") and not saved["markets"][market].get("single"):
                    saved["markets"][market].setdefault("single_leg",leg)
            if match.get("pick"):
                saved.setdefault("warn",bool((match.get("analysis") or {}).get("draw_alert")) or
                                 "平" in match["pick"] or ((match.get("points") or {}).get("平") or 0)>=25)
                both=(match.get("analysis") or {}).get("both_no_draw")
                if both is not None and "ttg" in legs:
                    saved.setdefault("both",both)
                lock_switch(saved,legs,now)
                if scope=="open" and saved["warn"]:
                    match["draw_switch"]=saved.get("switches",{}).get("single",{}).get("autoAlt")
            for code,offer in item.get("lottery_pools",{}).items():
                if offer.get("single") or offer.get("combo"):
                    saved.setdefault("offers",{}).setdefault(code,dict(offer,at=now.isoformat()))
    board["mixed_fixtures"] = recs


def result_index(history):
    out = {}
    for row in history.get("draws", []):
        if not valid_lock(row) or row.get("official_confirmation") is not True or not row.get("kickoff") or not row.get("match_no"):
            continue
        if row.get("void"):
            out[key(row)] = "void"
        else:
            try:
                h,a = (int(x) for x in (row.get("score") or "").split(":"))
                if min(h,a)>=0:
                    out[key(row)] = h,a
            except ValueError:
                pass
    return out


def leg_return(market, leg, score, width):
    if score is None:
        return None
    h,a = score
    if market == "crs":
        label = f"{h}:{a}"
        if label not in leg["labels"]:
            return 0
        actual = leg["labels"].index(label)
    elif market == "ttg":
        actual = min(7,h+a)
    else:
        diff = h-a+(leg["line"] if market=="hhad" else 0)
        actual = 0 if diff>0 else 1 if diff==0 else 2
    n = len(leg["picks"]) if width is None else width
    return leg["prices"][actual]/n if actual in leg["picks"][:n] else 0


def counters():
    # Eligible (including pending), completed, winning and gross payout per ¥1.
    return [0,0,0,0.]


def add(dst, src):
    for i in range(4):
        dst[i] += src[i]


def mul(state, factor):
    eligible, done, won, gross = state
    return [eligible,0,0,0.] if factor is None else [eligible,done,won if factor>0 else 0,gross*factor]


def apply_day(day_rows, outcomes, width, stats):
    # Generating combinations one match at a time prevents two plays in the same match.
    combo = {(0,0,""): [1,1,1,1.]}
    for row in sorted(day_rows,key=key,reverse=True):
        score = outcomes.get(key(row))
        if score == "void":
            continue
        updates = defaultdict(counters)
        for market, saved in row["markets"].items():
            single=saved.get("single_leg",saved)
            mask=1 << MARKETS.index(market)
            if (single["single"] and width>=single.get("min_width",1) and (width!=3 or market=="crs") and len(single["picks"])>=width
                    and (single.get("at") or row.get("at") or "")[:16].replace("T"," ")<row["kickoff"]):
                add(stats[(1,mask)],mul([1,1,1,1.],leg_return(market,single,score,width)))
            leg=saved.get("combo_leg",saved)
            if width==3 and market!="crs":
                continue
            at = (leg.get("at") or row.get("at") or "")[:16].replace("T"," ")
            if width<leg.get("min_width",1) or at>=row["kickoff"] or len(leg["picks"]) < width:
                continue
            factor = leg_return(market,leg,score,width)
            mask = 1 << MARKETS.index(market)
            if leg["combo"]:
                for (size, existing, last), state in combo.items():
                    if size < 5 and last < row["kickoff"]:
                        add(updates[(size+1,existing|mask,max(last,at))],mul(state,factor))
        for state, values in updates.items():
            add(combo.setdefault(state,counters()),values)
    for (size,mask,_), values in combo.items():
        if size >= 2:
            add(stats[(size,mask)],values)


def risk(profits):
    balance = peak = drawdown = 0
    for amount in profits:
        balance += amount
        peak = max(peak,balance)
        drawdown = max(drawdown,peak-balance)
    return dict(days=len(profits),positive=sum(x>0 for x in profits),drawdown=round(drawdown,2))


def summarize(history, now):
    # Merge imported legs once per match, preferring the original live lock.
    unique={}
    for r in sorted(history.get("mixed_replay",[]),key=lambda r:bool(r.get("imported"))):
        if r.get("imported") or not valid_lock(r):continue
        row=unique.setdefault((r["scope"],key(r)),dict(r,markets={}))
        for name,leg in r["markets"].items():
            row["markets"].setdefault(name,leg)
    history={**history,"mixed_replay":list(unique.values())}
    outcomes = result_index(history)
    report = {}
    for scope in ("open","listed"):
        days = defaultdict(list)
        for row in history.get("mixed_replay", []):
            if row["scope"] == scope and (now.date()-date.fromisoformat(row["day"])).days < 15:
                days[row["day"]].append(row)
        rows = [r for games in days.values() for r in games]
        entries = []
        for width in (1,2,3):
            stats = defaultdict(counters)
            daily = defaultdict(list)
            for day in sorted(days):
                batch = defaultdict(counters)
                apply_day(days[day],outcomes,width,batch)
                for k,values in batch.items():
                    add(stats[k],values)
                    if values[1]:
                        daily[k].append(round(STAKE*(values[3]-values[1]),2))
            for (size,mask), (count,done,hit,gross) in sorted(stats.items()):
                if not count:
                    continue
                gross = round(gross * STAKE, 2)
                cost = done * STAKE
                net = round(gross-cost,2)
                entries.append(dict(size=size,markets=[m for i,m in enumerate(MARKETS) if mask & (1<<i)],
                                    width=width,count=count,done=done,hit=hit,cost=cost,gross=gross,
                                    **risk(daily[(size,mask)]),net=net,roi=round(net/cost*100,2) if cost else None))
        report[scope] = dict(accounts={},fixtures=len(rows),priced=sum(bool(r["markets"]) for r in rows),entries=entries)
    for t in ticket_report(history,now):
        report[t["scope"]].setdefault("selected",[]).append(t)
    report["draw_audit"]=draw_audit(history,now)
    report["reference"]=direction_reference(history,now)
    settled=long_term(history)
    report["long_term"]=settled if any(settled.get(scope) for scope in ("open","listed")) else {}
    for scope in ("open","listed"):
        alerts=[r for r in history.get("mixed_replay",[]) if r["scope"]==scope and r.get("warn")]
        report[scope]["routes"]={(m or "missing"):sum(r.get("switches",{}).get("single",{}).get("autoAlt",{}).get("market")==m for r in alerts)
                                 for m in ("ttg","crs",None)}
    return report


def recommendations(fixtures, trio=False):
    days = defaultdict(list)
    for row in fixtures:
        days[issue_day(row)].append(row)
    for day, rows in days.items():
        for width in (1,2):
            best = {(0,0):(1.,[])}
            for row in rows:
                next_best = dict(best)
                for market, leg in row["markets"].items():
                    if trio and market not in ("had","ttg","crs"):
                        continue
                    n_picks = {"had":width,"ttg":2,"crs":3}[market] if trio else width
                    if not leg["combo"] or len(leg["prob"]) < n_picks:
                        continue
                    mask = 1 << MARKETS.index(market)
                    probability = sum(leg["prob"][:n_picks])/100
                    for (size,played), (score,legs) in best.items():
                        state = (size+1,played|mask)
                        if size==4 and state[1] & (1 << MARKETS.index("crs")):
                            continue
                        if size==5 or score*probability <= next_best.get(state,(0,[]))[0]:
                            continue
                        next_best[state]=(score*probability,legs+[{
                            "match_no":row["match_no"],"kickoff":row["kickoff"],"home":row["home"],"away":row["away"],
                            **{k:leg.get(k) for k in ("research_epoch","epoch_started_at","official_match_id","sale_verified","quote_at","sale_source_at","forecast_at","forecast_version","forecast_revision","locked_at","cutoff")},
                            "market":market,"line":leg["line"],"picks":leg["picks"][:n_picks],
                            "prob":leg["prob"][:n_picks],"prices":leg["prices"],"labels":leg.get("labels")
                        }])
                best=next_best
            for size in (2,3,4,5):
                options=[value for (n,mask),value in best.items() if n==size and mask.bit_count()>=(3 if trio else 2)]
                if options:
                    score,legs=max(options,key=lambda option:option[0])
                    yield dict(day=day,size=size,width=width,score=round(score*100,1),legs=legs)


def lock_recommendations(board, history, now):
    locked = history.setdefault("mixed_recommendations", [])
    known = {(row.get("scope","open"),row.get("strategy","best"),row["day"],row["size"],row["width"]) for row in locked}
    for scope in ("open","listed"):
        rows=[r for r in board.get("mixed_fixtures",[]) if (scope=="open" or r["listed"])
              and valid_lock(r) and strict_time(r["cutoff"])>now]
        for strategy in ("best","trio"):
            for row in recommendations(rows, strategy=="trio"):
                identity = (scope,strategy,row["day"],row["size"],row["width"])
                if identity not in known:
                    if not all(valid_lock(l) and strict_time(l["cutoff"])>now for l in row["legs"]):continue
                    locked.append(dict(row,**META,locked_at=now.isoformat(),cutoff=min(l["cutoff"] for l in row["legs"]),scope=scope,strategy=strategy,at=now.isoformat()))
                    known.add(identity)
    board["mixed_recommendations"] = [r for r in locked if all(
        valid_lock(leg) and strict_time(leg["cutoff"])>now for leg in r["legs"])]


def recommended_rates(history, now):
    rates = {size:[0,0] for size in (2,3,4,5)}
    for t in ticket_report(history,now):
        if t["scope"]=="open" and t["strategy"]=="best":
            rates[t["size"]][0]+=t["hit"]
            rates[t["size"]][1]+=t["done"]
    return rates


def draw_audit(history, now):
    outcomes = result_index(history)
    samples = alerts = draws = caught = missed_dual = 0
    seen = set()
    for row in history.get("diagnostics", []):
        k = key(row)
        score = outcomes.get(k)
        if k in seen or score in (None,"void") or not 0 <= (now.date()-date.fromisoformat(issue_day(row))).days < 15:
            continue
        if not row.get("at") or row["at"][:16].replace("T"," ")>=row["kickoff"]:
            continue
        seen.add(k)
        samples += 1
        warn = bool(row.get("analysis",{}).get("draw_alert"))
        alerts += warn
        if score[0]==score[1]:
            draws += 1
            caught += warn
            missed_dual += "平" not in row.get("pick",[])
    return dict(samples=samples,alerts=alerts,draws=draws,caught=caught,missed_dual=missed_dual)


def ticket_report(history, now):
    outcomes = result_index(history)
    groups = defaultdict(lambda: defaultdict(counters))
    for ticket in history.get("mixed_recommendations", []):
        day = ticket["day"]
        if (now.date()-date.fromisoformat(day)).days >= 15:
            continue
        legs=ticket["legs"]
        if not all(valid_lock(l) for l in legs) or ticket.get("research_epoch")!=META["research_epoch"]:continue
        scores=[outcomes.get(key(leg)) for leg in legs]
        if "void" in scores or any(ticket["at"][:16].replace("T"," ")>=leg["kickoff"] for leg in legs):
            continue
        group=(ticket.get("scope","open"),ticket.get("strategy","best"),ticket["size"],ticket["width"])
        values=groups[group][day]
        values[0]+=1
        if None in scores:
            continue
        gross=STAKE
        for leg,score in zip(legs,scores):
            gross*=leg_return(leg["market"],leg,score,None)
        values[1]+=1
        values[2]+=gross>0
        values[3]+=gross
    entries=[]
    for (scope,strategy,size,width),days in sorted(groups.items()):
        count,done,hit,gross=map(sum,zip(*days.values()))
        cost=done*STAKE
        net=round(gross-cost,2)
        profits=[v[3]-STAKE*v[1] for day,v in sorted(days.items()) if v[1]]
        entries.append(dict(scope=scope,strategy=strategy,size=size,width=width,count=count,done=done,
                            hit=hit,cost=cost,gross=round(gross,2),net=net,
                            roi=round(100*net/cost,2) if cost else None,**risk(profits)))
    return entries


def direction_reference(history, now):
    """Historic comparison snapshots lack sale flags. Never count them as confirmed tickets."""
    from datetime import datetime
    groups = defaultdict(list)
    scores = {}
    seen = set()
    for r in sorted(history.get("comparison", []),key=lambda x:x.get("at","")):
        if not r.get("at") or not r.get("kickoff") or r.get("void") or r.get("result") not in LABELS:
            continue
        stamp = datetime.fromisoformat(r["at"])
        if not stamp.tzinfo or stamp >= datetime.fromisoformat(r["kickoff"]).replace(tzinfo=stamp.tzinfo):
            continue
        if not 0 <= (now.date()-stamp.date()).days < 15:
            continue
        prices = [(r.get("odds") or {}).get(n) for n in ("home","draw","away")]
        probs = r.get("new") or []
        if not all(isinstance(v,(int,float)) and isfinite(v) and v>1 for v in prices) or len(probs)!=3:
            continue
        fid=r.get("api_fixture_id")
        if not fid or fid in seen:
            continue
        seen.add(fid)
        row=dict(kickoff=r["kickoff"],match_no=str(fid),home=r["home"],away=r["away"],at=r["at"])
        order=sorted(range(3),key=lambda i:-probs[i])
        row["markets"]={"had":dict(prices=prices,picks=order[:2],single=True,combo=True)}
        row["warn"]="防平" in r.get("tags",[]) or probs[1]>=.25 or 1 in order[:2] or bool((r.get("analysis") or {}).get("draw_alert"))
        scores[key(row)]=[(1,0),(0,0),(0,1)][LABELS.index(r["result"])]
        groups[stamp.date().isoformat()].append(row)
    entries=[]
    for width in (1,2):
        for skip in (False,True):
            days=defaultdict(list)
            for day in sorted(groups):
                stats=defaultdict(counters)
                apply_day([r for r in groups[day] if not (skip and r["warn"])],scores,width,stats)
                for (size,_),values in stats.items():
                    days[size].append(values)
            for size,values in sorted(days.items()):
                count,done,hit,gross=map(sum,zip(*values))
                cost=done*STAKE
                net=round(STAKE*gross-cost,2)
                entries.append(dict(width=width,size=size,skip=skip,count=count,done=done,hit=hit,
                    markets=["had"],cost=cost,gross=round(STAKE*gross,2),net=net,roi=round(100*net/cost,2),
                    **risk([round(STAKE*(v[3]-v[1]),2) for v in values])))
    return entries


def variants(row, score, half, mode):
    """Yield one virtual return per eligible way to play this fixture."""
    for market, saved in row["markets"].items():
        leg=saved.get(mode+"_leg",saved)
        if not leg.get(mode):
            continue
        at=(leg.get("at") or row.get("at",""))[:16].replace("T"," ")
        if not at or at>=row["kickoff"]:
            continue
        for width in range(leg.get("min_width",1),len(leg["picks"])+1):
            yield market+str(width),leg_return(market,leg,score,width),at
        if market=="ttg" and row.get("warn") is False and row.get("both",0)>=50 and all(leg["prices"][3:]):
            yield "both3",leg_return(market,dict(leg,picks=list(range(3,8))),score,5),at
        if market!="had" or "warn" not in row:
            continue
        first=leg["picks"][0]
        actual=0 if score[0]>score[1] else 1 if score[0]==score[1] else 2
        def paid(picks):
            return leg["prices"][actual]/len(picks) if actual in picks else 0
        if row["warn"]:
            yield "alertDraw",paid([1]),at
            yield "hedge",paid(list(dict.fromkeys([first,1]))),at
            yield "switch",paid([1]),at
        else:
            yield "skip",paid([first]),at
            yield "hedge",paid([first]),at
            yield "switch",paid([first]),at
        if first==1:
            yield "firstDraw",paid([first]),at
    for policy,chosen in row.get("switches",{}).get(mode,{}).items():
        at=chosen["at"][:16].replace("T"," ")
        if at<row["kickoff"]:
            factor=leg_return(chosen["market"],chosen["leg"],score,None)
            yield policy,factor,at
            if row.get("warn"):
                yield policy+"Only",factor,at
    # Half/full has no seven-dimensional forecast. Track only a labelled odds baseline.
    pool=row.get("offers",{}).get("hafu",{})
    if pool.get(mode) and half and pool["at"][:16].replace("T"," ")<row["kickoff"]:
        try:
            h,a=map(int,half.split(":"))
        except ValueError:
            return
        def side(x,y):
            return 0 if x>y else 1 if x==y else 2
        actual=side(h,a)*3+side(*score)
        prices=pool["prices"]
        order=sorted((i for i,v in enumerate(prices) if v and v>1),key=prices.__getitem__)
        for n in (1,2):
            if len(order)>=n:
                yield "hafu"+str(n),prices[actual]/n if actual in order[:n] else 0,pool["at"][:16].replace("T"," ")


def long_day(games, outcomes, halves):
    # Each state retains the union of contributing fixtures, not a count of legs.
    totals=defaultdict(lambda:[0,0,0.,0,0])
    combo={((),""):[1,1,1.,0]}
    for pos,r in enumerate(sorted(games,key=key,reverse=True)):
        score=outcomes.get(key(r))
        if score in (None,"void"):
            continue
        bit=1<<pos
        for name,factor,_ in variants(r,score,halves.get(key(r)),"single"):
            s=totals[(name,)]
            s[0]+=1
            s[1]+=factor>0
            s[2]+=factor
            s[3]|=bit
            s[4]+=0<factor<=1
        next_states={}
        for name,factor,at in variants(r,score,halves.get(key(r)),"combo"):
            for (names,last),(count,hits,gross,bits) in combo.items():
                if last>=r["kickoff"]:
                    continue
                # Draw policies are separate controlled experiments.
                if names and (name in POLICIES or names[0] in POLICIES) and names[0]!=name:
                    continue
                group=tuple(sorted((*names,name)))
                state=(group,max(at,last))
                n=count
                h=hits if factor>0 else 0
                g=gross*factor
                if len(group)>1:
                    t=totals[group]
                    t[0]+=n
                    t[1]+=h
                    t[2]+=g
                    t[3]|=bits|bit
                if len(group)<5:
                    s=next_states.setdefault(state,[0,0,0.,0])
                    s[0]+=n
                    s[1]+=h
                    s[2]+=g
                    s[3]|=bits|bit
        for state,(n,h,g,b) in next_states.items():
            s=combo.setdefault(state,[0,0,0.,0])
            s[0]+=n
            s[1]+=h
            s[2]+=g
            s[3]|=b
    return totals


POLICIES=("both3","alertDraw","firstDraw","skip","hedge","switch","autoAlt","scoreAlt","goalAlt","autoAltOnly","scoreAltOnly","goalAltOnly")


def long_term(history):
    outcomes=result_index(history)
    halves={key(r):r.get("half") for r in history.get("draws",[]) if r.get("kickoff") and r.get("match_no")}
    report={}
    for scope in ("open","listed"):
        days=defaultdict(dict)
        for r in history.get("mixed_replay",[]):
            if r["scope"]==scope:
                days[r["day"]].setdefault(key(r),r)
        grouped=defaultdict(list)
        for day in sorted(days):
            for names,(n,h,g,bits,loss) in long_day(days[day].values(),outcomes,halves).items():
                grouped[names].append((n,h,round(STAKE*g,2),bits.bit_count(),loss))
        tickets=defaultdict(dict)
        for t in history.get("mixed_recommendations",[]):
            if t.get("scope","open")!=scope:
                continue
            legs=t["legs"]
            scores=[outcomes.get(key(leg)) for leg in legs]
            if any(s in (None,"void") for s in scores) or any(t["at"][:16].replace("T"," ")>=l["kickoff"] for l in legs):
                continue
            gross=STAKE
            for leg,score in zip(legs,scores):
                gross*=leg_return(leg["market"],leg,score,None)
            names=(t.get("strategy","best")+str(t["width"]),)*len(legs)
            tickets[names][t["day"]]=(1,int(gross>0),round(gross,2),len(set(map(key,legs))),int(0<gross<=STAKE))
        for names,by_day in tickets.items():
            grouped[names]=[by_day[d] for d in sorted(by_day)]
        results=[]
        for names,values in sorted(grouped.items()):
            done,hits,gross,samples,loss=map(sum,zip(*values))
            cost=done*STAKE
            profits=[round(v[2]-v[0]*STAKE,2) for v in values]
            # The confirmation period starts on the next issue day after 100 matches.
            observed=0
            check=check_cost=check_net=0
            for v,profit in zip(values,profits):
                if observed>=100:
                    check+=v[3]
                    check_cost+=v[0]*STAKE
                    check_net+=profit
                observed+=v[3]
            results.append(dict(names=names,samples=samples,done=done,hit=hits,gross=round(gross,2),cost=cost,
                net=round(gross-cost,2),roi=round((gross/cost-1)*100,2),loss=loss if len(names)==1 or names[0].startswith(("trio","best")) else None,
                train_roi=round(100*(gross-cost-check_net)/(cost-check_cost),2),
                check=check,check_roi=round(100*check_net/check_cost,2) if check_cost else None,**risk(profits)))
        report[scope]=results
    return report


def historical_accounts(history,scope):
    """Flat-stake comparison only. Older forecasts may lack single-sale eligibility."""
    sale={key(r):r for r in history.get("sale",[])}
    listed={key(r) for r in history.get("listed",[])}
    draws={key(r):r for r in history.get("draws",[]) if r.get("archived") and not r.get("void")
           and r.get("result") in LABELS and (scope=="open" or key(r) in listed)}
    rows=[]
    for k,r in sorted(draws.items()):
        s=sale.get(k,{})
        single=s.get("single")
        dual=s.get("dual") or []
        if single not in LABELS or len(dual)!=2 or len(set(dual))!=2 or not set(dual)<=set(LABELS):
            continue
        pool=r.get("lottery_pools",{}).get("had") or {}
        prices=pool.get("prices") or [(r.get("odds") or {}).get(n) for n in ("home","draw","away")]
        at=(pool.get("at") or r.get("odds_at") or "")[:16].replace("T"," ")
        if not at or at>=k[0] or len(prices)!=3 or not all(isinstance(p,(int,float)) and isfinite(p) and p>1 for p in prices):
            continue
        result=r["result"]
        sp=prices[LABELS.index(result)]
        rows.append(dict(game=f"{k[1]} {k[2]} vs {k[3]}",result=result,single=single,dual=dual,
                         one=round(STAKE*sp,2) if single==result else 0,
                         two=round(STAKE*sp/2,2) if result in dual else 0))
    cost=len(rows)*STAKE
    accounts={}
    for name in ("one","two"):
        gross=round(sum(r[name] for r in rows),2)
        accounts[name]=dict(hit=sum(r[name]>0 for r in rows),cost=cost,gross=gross,net=round(gross-cost,2))
    return dict(count=len(draws),rows=rows,**accounts)
