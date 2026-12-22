"""Pre-match snapshots and per-unit lottery simulations."""
from collections import defaultdict
from datetime import date
from math import isfinite

MARKETS = ("had", "hhad", "ttg", "crs")
LABELS = ("主胜","平","客胜")
STAKE = 2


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
            choices[market] = dict(pool,line=line,picks=picks,prob=probabilities)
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
    snap = history.setdefault("mixed_replay", [])
    known = {(r["scope"],key(r)):r for r in snap}
    recs = []
    for item in board.get("goal_fixtures", []):
        match = rows.get(key(item), {})
        if item.get("started") or match.get("started") or item["kickoff"] <= now.strftime("%Y-%m-%d %H:%M"):
            continue
        if match.get("result") or match.get("void") or item.get("void"):
            continue
        legs = selection(item,match)
        for leg in legs.values():
            leg["at"]=now.isoformat()
        recs.append(dict(kickoff=item["kickoff"], match_no=item["match_no"],
                         home=item["home"],away=item["away"],listed=key(item) in featured,markets=legs))
        for scope in ("open","listed"):
            if scope == "listed" and key(item) not in featured:
                continue
            identity = (scope,key(item))
            if identity not in known:
                record = dict(scope=scope,kickoff=item["kickoff"],match_no=item["match_no"],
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
        if not row.get("kickoff") or not row.get("match_no"):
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


def risk(profits):
    balance = peak = drawdown = 0
    for amount in profits:
        balance += amount
        peak = max(peak,balance)
        drawdown = max(drawdown,peak-balance)
    return dict(days=len(profits),positive=sum(x>0 for x in profits),drawdown=round(drawdown,2))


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
                        if size==5 or (size==4 and (played|mask)&(1<<MARKETS.index("crs"))) or score*probability <= next_best.get(state,(0,[]))[0]:
                            continue
                        next_best[state]=(score*probability,legs+[{
                            "match_no":row["match_no"],"kickoff":row["kickoff"],"home":row["home"],"away":row["away"],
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
              and r["kickoff"]>now.strftime("%Y-%m-%d %H:%M")]
        for strategy in ("best","trio"):
            for row in recommendations(rows, strategy=="trio"):
                identity = (scope,strategy,row["day"],row["size"],row["width"])
                if identity not in known:
                    locked.append(dict(row,scope=scope,strategy=strategy,at=now.isoformat()))
                    known.add(identity)
    board["mixed_recommendations"] = [r for r in locked if all(
        leg["kickoff"] > now.strftime("%Y-%m-%d %H:%M") for leg in r["legs"])]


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


# All money in the accumulator is in cents. One unit per Cartesian outcome.
def rounded(a,b):
    q,r=divmod(a,b)
    return q+int(2*r>b or (2*r==b and q%2))


def prize(product,n):
    cents=rounded(200*product,100**n)
    return min(cents,20000000 if n<=3 else 50000000)


def tax(gross):
    return rounded(gross,5) if gross>1000000 else 0


def variants(row, score, half, mode):
    # Raw price, number of selections, lock time, maximum pass size.
    final=score if isinstance(score,tuple) else (0,0)
    def offer(name,market,leg,picks,when):
        at=(when or "")[:16].replace("T"," ")
        if not at or at>=row["kickoff"] or not picks:
            return
        prices=leg["prices"]
        if not all(i<len(prices) and prices[i] and prices[i]>1 for i in picks):
            return
        sp=leg_return(market,dict(leg,picks=picks),final,None)*len(picks)
        yield name,round(100*sp),len(picks),at,4 if market in ("crs","hafu") else 5
    for market,saved in row["markets"].items():
        leg=saved.get(mode+"_leg",saved)
        if not leg.get(mode):
            continue
        at=leg.get("at") or row.get("at")
        picks=leg["picks"]
        for w in range(leg.get("min_width",1),len(picks)+1):
            yield from offer(market+str(w),market,leg,picks[:w],at)
        if market=="ttg" and row.get("warn") is False and row.get("both",0)>=50:
            yield from offer("both3",market,leg,list(range(3,8)),at)
        if market=="had" and "warn" in row and picks:
            first=picks[:1]
            policies={"skip":first,"switch":first,"hedge":first}
            if row["warn"]:
                policies={"alertDraw":[1],"switch":[1],"hedge":list(dict.fromkeys(first+[1]))}
            if first==[1]:
                policies["firstDraw"]=first
            for name,ids in policies.items():
                yield from offer(name,market,leg,ids,at)
    for name,chosen in row.get("switches",{}).get(mode,{}).items():
        for label in ([name,name+"Only"] if row.get("warn") else [name]):
            yield from offer(label,chosen["market"],chosen["leg"],chosen["leg"]["picks"],chosen["at"])
    pool=row.get("offers",{}).get("hafu",{})
    if pool.get(mode) and pool["at"][:16].replace("T"," ")<row["kickoff"]:
        try:
            h,a=map(int,(half or "").split(":"))
        except ValueError:
            if score not in (None,"void"):
                return
            h=a=0
        def side(x,y):
            return 0 if x>y else 1 if x==y else 2
        actual=side(h,a)*3+side(*final)
        prices=pool["prices"]
        order=sorted((i for i,v in enumerate(prices) if v and v>1),key=prices.__getitem__)
        for n in (1,2):
            if len(order)>=n:
                yield "hafu"+str(n),round(100*prices[actual]) if actual in order[:n] else 0,n,pool["at"][:16].replace("T"," "),4


POLICIES=("both3","alertDraw","firstDraw","skip","hedge","switch","autoAlt","scoreAlt","goalAlt","autoAltOnly","scoreAltOnly","goalAltOnly")


def empty():
    return dict(count=0,done=0,hit=0,cents=0,bits=0,loss=0,units=0,pending=0)


def settle_line(t,sp,units,copies,n,count,bits):
    if sp is None:
        t["count"]+=count
        t["pending"]+=units*count
    elif n:
        gross=prize(sp,n)*copies
        t["count"]+=count
        t["done"]+=count
        t["hit"]+=count*int(gross>0)
        t["cents"]+=gross*count
        t["bits"]|=bits
        t["loss"]+=count*int(0<gross<=200*units)
        t["units"]+=units*count


def long_day(games,outcomes,halves):
    totals=defaultdict(empty)
    # Merge equal price products only. Round and cap each winning unit before summing.
    states={((),"",1,1,1,0,5):[1,0]}
    for pos,r in enumerate(sorted(games,key=key,reverse=True)):
        score=outcomes.get(key(r))
        void=score=="void"
        bit=0 if void else 1<<pos
        half=halves.get(key(r))
        if not void:
            for name,sp,w,at,limit in variants(r,score,half,"single"):
                settle_line(totals[(name,)],None if score is None else sp,w,1,1,1,bit)
        updates=defaultdict(lambda:[0,0])
        for name,sp,w,at,limit in variants(r,score,half,"combo"):
            for (names,last,raw,units,copies,n,cap),(count,bits) in states.items():
                if last>=r["kickoff"] or len(names)>=limit:
                    continue
                if names and (name in POLICIES or names[0] in POLICIES) and names[0]!=name:
                    continue
                group=tuple(sorted((*names,name)))
                product=None if score is None or raw is None else raw*(1 if void else sp)
                args=(product,units*w,copies*(w if void else 1),n+int(not void))
                if names:
                    settle_line(totals[group],*args,count,bits|bit)
                if len(group)<min(cap,limit):
                    entry=updates[group,max(last,at),*args,min(cap,limit)]
                    entry[0]+=count
                    entry[1]|=bits|bit
        for state,(count,bits) in updates.items():
            entry=states.setdefault(state,[0,0])
            entry[0]+=count
            entry[1]|=bits
    return totals


def report_row(values):
    done=hits=loss=samples=check=check_cost=check_net=cost=gross=fees=count=pending=0
    profits=[]
    for v in values:
        count+=v["count"]
        pending+=v["pending"]*2
        if not v["done"]:
            continue
        done+=v["done"]
        hits+=v["hit"]
        loss+=v["loss"]
        stake=v["units"]*200
        charge=tax(v["cents"])
        profit=v["cents"]-charge-stake
        profits.append(profit/100)
        gross+=v["cents"]
        fees+=charge
        cost+=stake
        games=v["bits"].bit_count()
        if samples>=100:
            check+=games
            check_cost+=stake
            check_net+=profit
        samples+=games
    net=gross-fees-cost
    return dict(count=count,done=done,hit=hits,loss=loss,samples=samples,check=check,pending=pending,
        cost=cost/100,gross=gross/100,tax=fees/100,net=net/100,roi=round(100*net/cost,2) if cost else None,
        train_roi=round(100*(net-check_net)/(cost-check_cost),2) if cost else None,
        check_roi=round(100*check_net/check_cost,2) if check_cost else None,**risk(profits))


def ticket_report(history,now):
    return [t for scope in ("open","listed") for t in model_rows(history,scope,result_index(history),now)[1]]


def model_rows(history,scope,outcomes,now):
    tickets=defaultdict(dict)
    for t in history.get("mixed_recommendations",[]):
        if t.get("scope","open")!=scope:
            continue
        legs=t["legs"]
        if len(set(map(key,legs)))!=len(legs) or any(t["at"][:16].replace("T"," ")>=l["kickoff"] for l in legs):
            continue
        raw=units=copies=1
        n=0
        for leg in legs:
            if len(legs)>4 and leg["market"] in ("crs","hafu"):
                break
            w=len(leg["picks"])
            if not w or not all((leg["prices"][i] or 0)>1 for i in leg["picks"]):
                break
            units*=w
            score=outcomes.get(key(leg))
            if score=="void":
                copies*=w
            elif score is None:
                raw=None
            elif raw is not None:
                raw*=round(100*w*leg_return(leg["market"],leg,score,None))
                n+=1
        else:
            entry=empty()
            settle_line(entry,raw,units,copies,n,1,(1<<n)-1)
            if entry["count"]:
                tickets[t.get("strategy","best"),len(legs),t["width"]].setdefault(t["day"],entry)
    long,short=[],[]
    for (strategy,size,width),days in sorted(tickets.items()):
        long.append(dict(names=(strategy+str(width),)*size,**report_row([days[d] for d in sorted(days)])))
        recent=[days[d] for d in sorted(days) if 0<=(now.date()-date.fromisoformat(d)).days<15]
        if recent:
            short.append(dict(scope=scope,strategy=strategy,size=size,width=width,**report_row(recent)))
    return long,short


def summarize(history,now):
    outcomes=result_index(history)
    halves={key(r):r.get("half") for r in history.get("draws",[]) if r.get("kickoff") and r.get("match_no")}
    report=dict(long_term={},draw_audit=draw_audit(history,now))
    for scope in ("open","listed"):
        days=defaultdict(dict)
        seen=set()
        for r in history.get("mixed_replay",[]):
            if r["scope"]==scope and key(r) not in seen:
                days[r["day"]][key(r)]=r
                seen.add(key(r))
        grouped=defaultdict(list)
        recent=defaultdict(lambda:defaultdict(empty))
        rows=[]
        for day in sorted(days):
            games=days[day].values()
            active=0<=(now.date()-date.fromisoformat(day)).days<15
            if active:
                rows.extend(games)
            for names,v in long_day(games,outcomes,halves).items():
                if not v["count"]:
                    continue
                grouped[names].append(v)
                if active and all(name[:-1] in MARKETS for name in names) and len({name[-1] for name in names})==1:
                    markets=tuple(m for m in MARKETS if any(name[:-1]==m for name in names))
                    target=recent[len(names),markets,int(names[0][-1])][day]
                    for k,value in v.items():
                        if k=="bits":
                            target[k]|=value
                        else:
                            target[k]+=value
        long,selected=model_rows(history,scope,outcomes,now)
        report["long_term"][scope]=long+[dict(names=names,**report_row(values)) for names,values in sorted(grouped.items())]
        entries=[dict(size=size,markets=list(markets),width=width,**report_row(list(data.values())))
                 for (size,markets,width),data in sorted(recent.items())]
        alerts=[r for r in history.get("mixed_replay",[]) if r["scope"]==scope and r.get("warn")]
        routes={(m or "missing"):sum(r.get("switches",{}).get("single",{}).get("autoAlt",{}).get("market")==m for r in alerts)
                for m in ("ttg","crs",None)}
        report[scope]=dict(fixtures=len(rows),priced=sum(bool(r["markets"]) for r in rows),entries=entries,selected=selected,routes=routes,archive=archive_report(history,scope))
    return report


def archive_report(history,scope):
    """Imported predictions lack some timestamps. Keep them out of prospective trials."""
    sale={key(r):r for r in history.get("sale",[])}
    listed={key(r) for r in history.get("listed",[])}
    locks={key(r):r for r in history.get("market_locks",[])}
    results=result_index(history)
    seen=set()
    rows=defaultdict(lambda:dict(total=0,hits=0,priced=0,won=0,cost=0,gross=0))
    def record(name,picks,actual,prices):
        item=rows[name]
        item["total"]+=1
        item["hits"]+=int(actual in picks)
        if all(i<len(prices) and (prices[i] or 0)>1 for i in picks):
            item["priced"]+=1
            item["cost"]+=2*len(picks)
            if actual in picks:
                item["won"]+=1
                item["gross"]=round(item["gross"]+prices[actual]*2,2)
    for r in history.get("draws",[]):
        if not r.get("archived"):
            continue
        k=key(r)
        if k in seen or results.get(k) in (None,"void") or (scope=="listed" and k not in listed):
            continue
        seen.add(k)
        h,a=results[k]
        pools=r.get("lottery_pools",{})
        odds=r.get("odds") or {}
        def prices(code,prefix):
            return pools.get(code,{}).get("prices") or [odds.get(prefix+s) for s in ("home","draw","away")]
        s=sale.get(k,{})
        dual=s.get("dual") or []
        if s.get("single") in LABELS and len(dual)==2 and all(x in LABELS for x in dual):
            actual=0 if h>a else 1 if h==a else 2
            for name,picks in [("单向",[s["single"]]),("双向",dual)]:
                record(name,[LABELS.index(x) for x in picks],actual,prices("had",""))
            if "平" not in dual:
                record("双向无平时单选",[LABELS.index(s["single"])],actual,prices("had",""))
        lock=locks.get(k,{})
        goal=lock.get("goal",{})
        line=lock.get("line",{})
        if goal.get("at") and goal["at"][:16].replace("T"," ")<r["kickoff"] and goal.get("source")=="model":
            record("进球数区间",[goal["span"],goal["span"]+1],min(h+a,7),pools.get("ttg",{}).get("prices",[]))
        if line.get("at") and line["at"][:16].replace("T"," ")<r["kickoff"]:
            diff=h-a+line["value"]
            available=pools.get("hhad",{}).get("line",r.get("handicap"))
            record("让球",[line["pick"]],0 if diff>0 else 1 if diff==0 else 2,
                   prices("hhad","handicap_") if str(available).lstrip("+")==str(line["value"]) else [])
    return dict(count=len(seen),rows=rows)
