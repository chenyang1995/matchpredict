"""Replay only timestamped, pre-match records. No later odds or outcome-based pairing."""
from collections import defaultdict
from datetime import datetime, timedelta
from math import isfinite
from comparison import LABELS, PRICES
from sale_fresh import forecast_ready,lock_meta,valid_lock


STAKE = 100


def replay(rows):
    seen, games, pending = set(), [], {}
    books = {"single": [], "dual": [], "pair": []}
    def add(kind, legs):
        # The first match must still be open at the time the second is locked.
        result = None
        if all(p.get("result") in LABELS or p.get("void") for p, _, _ in legs):
            if all(p.get("void") for p, _, _ in legs):
                return
            paid = STAKE / 2 if kind == "dual" else STAKE
            for p, picks, _ in legs:
                if p.get("void"):
                    continue
                label = p["result"]
                paid *= p["odds"][PRICES[LABELS.index(label)]] if label in picks else 0
            result = round(paid-STAKE, 2)
        books[kind].append((legs[-1][0]["kickoff"][:10], result))

    for p in rows:
        try:
            when = datetime.fromisoformat(p["at"])
            kickoff = datetime.fromisoformat(p["kickoff"]).replace(tzinfo=when.tzinfo)
            odds = [p["odds"][k] for k in PRICES]
            probs = p["new"]
            if not when.tzinfo or when >= kickoff or not p.get("api_fixture_id") or len(probs)!=3:
                continue
            if not all(isfinite(v) and v>1 for v in odds):
                continue
            ranked = sorted(LABELS,key=lambda k:-probs[LABELS.index(k)])
            if len(set(ranked[:2]))==2 and set(ranked[:2])<=set(LABELS):
                games.append((when,p,ranked,kickoff))
        except (KeyError,ValueError,TypeError):
            continue
    for at,p,picks,kick in sorted(games,key=lambda x:(x[0],x[1]["api_fixture_id"])):
        if p["api_fixture_id"] in seen:
            continue
        seen.add(p["api_fixture_id"])
        add("single", [(p,picks[:1],kick)])
        add("dual", [(p,picks[:2],kick)])
        # Older records had no scan id. Use fixed ten-minute blocks for historical replay only.
        batch = p.get("batch") or int(at.timestamp()//600)
        first = pending.pop(batch,None)
        if first and first[2]>at:
            add("pair",[first,(p,picks[:1],kick)])
        else:
            pending[batch]=(p,picks[:1],kick)

    def metrics(tickets, unit):
        done = [v for _,v in tickets if v is not None]
        net = peak = dd = streak = worst = 0
        for v in done:
            net += v
            peak=max(peak,net)
            dd=max(dd,peak-net)
            streak=streak+1 if v<0 else 0
            worst=max(streak,worst)
        cost=len(done)*unit
        return dict(count=len(done),pending=len(tickets)-len(done),cost=cost,net=round(net,2),
                    roi=round(net*100/cost,2) if cost else None,drawdown=round(dd,2),loss_run=worst)
    out={"eligible":len(seen),"excluded":len(rows)-len(seen)}
    for kind, tickets in books.items():
        unit=STAKE
        monthly=defaultdict(list)
        for t in tickets:
            monthly[t[0][:7]].append(t)
        out[kind]=dict(**metrics(tickets,unit),months={k:metrics(v,unit) for k,v in monthly.items()})
    return out


def lock_markets(history, board, stamp):
    rows={(r["kickoff"],r["match_no"]):r for k in ("primary","secondary","board") for r in board.get(k,[])}
    log=history.setdefault("market_locks",[])
    index={(x["kickoff"],x["match_no"]):x for x in log}
    for g in board.get("goal_fixtures",[]):
        key=g["kickoff"],g["match_no"]
        row=rows.get(key,{})
        if not forecast_ready(row,stamp) or g["kickoff"]<=stamp.strftime("%Y-%m-%d %H:%M") or g.get("started") or row.get("started"):
            continue
        a=row.get("analysis") or {}
        estimate=g.get("estimate")
        line=a.get("line")
        prices=[(row.get("odds") or {}).get("handicap_"+k) or 0 for k in PRICES]
        valid=g.get("line_open",True) is not False and a.get("handicap") and line is not None and min(prices)>1
        if not valid and not estimate:
            continue
        if key not in index:
            index[key]=dict(lock_meta(row,stamp),kickoff=key[0],match_no=key[1],home=g["home"],away=g["away"])
            log.append(index[key])
        item=index[key]
        if row.get("api_fixture_id"):
            item.setdefault("api_fixture_id",row["api_fixture_id"])
        if estimate and estimate.get("source")=="model":
            if g.get("goal_ranked"):
                item.setdefault("rank_goal",dict(span=estimate["span"],at=stamp.isoformat()))
            goal=dict(span=estimate["span"],low=estimate["low"],source=estimate["source"],at=stamp.isoformat(),model_version=a.get("score_model","legacy-dc"))
            baseline=(a.get("legacy_score_goals")or{}).get("span")
            if goal["model_version"]!="legacy-dc" and isinstance(baseline,int):
                goal["baseline_span"]=baseline
            item.setdefault("goal",goal)
        if valid and row.get("line_fallback"):
            item.setdefault("fallback",dict(row["line_fallback"],at=stamp.isoformat()))
        if valid:
            prob=a["handicap"]
            top,second,_=sorted(range(3),key=lambda i:-prob[i])
            if g.get("line_ranked"):
                item.setdefault("rank_line",dict(value=line,pick=top,at=stamp.isoformat()))
            item.setdefault("line",dict(value=line,pick=top,at=stamp.isoformat(),
                firm=prob[top]>=45 and prob[top]-prob[second]>=10 and prices[top]==min(prices)))


def report(history):
    scores={(r["kickoff"],r["match_no"]):r for r in history.get("draws",[]) if valid_lock(r) and r.get("official_confirmation") is True and r.get("score") and not r.get("void")}
    out={k:[0,0] for k in ("range","size","handicap","firm","model","market","rank_goal","rank_line")}
    def add(name,hit):
        out[name][0]+=int(hit)
        out[name][1]+=1
    seen=set()
    for x in history.get("market_locks",[]):
        if not valid_lock(x) or x["official_match_id"] in seen:continue
        r=scores.get((x["kickoff"],x["match_no"]))
        if not r or x["official_match_id"]!=r["official_match_id"] or (x["home"],x["away"])!=(r["home"],r["away"]):
            continue
        seen.add(x["official_match_id"])
        h,a=map(int,r["score"].split(":"))
        if "rank_goal" in x:
            span=x["rank_goal"]["span"]
            add("rank_goal",span<=min(7,h+a)<=span+1)
        if "rank_line" in x:
            line=x["rank_line"]
            diff=h+line["value"]-a
            add("rank_line",line["pick"]==(0 if diff>0 else 1 if diff==0 else 2))
        if "goal" in x:
            g=x["goal"]
            ok=g["span"]<=min(7,h+a)<=g["span"]+1
            add("range",ok)
            add(g["source"],ok)
            if g["low"]!=50:
                add("size",(g["low"]>50)==(h+a<=2))
        if "line" in x:
            l=x["line"]
            delta=h+l["value"]-a
            ok=l["pick"]==(0 if delta>0 else 1 if delta==0 else 2)
            add("handicap",ok)
            if l["firm"]:
                add("firm",ok)
    return out


def monitor(board, history, api, now):
    q={k:api[k] for k in ("spent","results","remaining","limited")}
    day=now.date().isoformat()
    usage=history.setdefault("api_usage",{})
    usage[day]=usage.get(day,0)+q["spent"]+q["results"]
    board["quota"]=dict(q,day=day,today=usage[day],budget=7500)
    rows=history.get("comparison",[])
    board["quota"]["overdue"]=sum(1 for x in history.get("draws",[]) if not x.get("result") and not x.get("void")
        and x.get("kickoff") and x["kickoff"]<(now-timedelta(hours=3)).strftime("%Y-%m-%d %H:%M"))
    board["validation"]={"review":review(rows),"markets":report(history),
                         "live":{}}


def review(rows):
    """Diagnostic groups, using only features recorded before kick-off."""
    stats=defaultdict(lambda:[0,0])
    def tally(key,ok):
        stats[key][0]+=int(ok)
        stats[key][1]+=1
    seen=set()
    for r in rows:
        if not valid_lock(r) or r.get("official_confirmation") is not True or r["official_match_id"] in seen:continue
        seen.add(r["official_match_id"])
        result=r.get("result")
        if result not in LABELS or r.get("void"):
            continue
        top=LABELS[r["new"].index(max(r["new"]))]
        price=(r.get("odds") or {}).get(PRICES[LABELS.index(top)])
        if price and price>1:
            tally("low" if price<1.5 else "other",result==top)
        tally("home",top=="主胜")
        tally("actual_home",result=="主胜")
        if r.get("version")!=150:
            continue
        warn="防平" in r["tags"] or (r.get("analysis") or {}).get("draw_alert")
        if warn:
            tally("warn_draw",result=="平")
        if result=="平":
            tally("recall",warn)
        votes=[r.get("model_pick"),r.get("market_pick"),(r.get("performance") or {}).get("pick")]
        if votes[2] in LABELS:
            tally("third",votes[2]==result)
            if all(x in LABELS for x in votes):
                tally("consensus" if len(set(votes))==1 else "split",top==result)
        if "数据不足" in r["tags"]:
            tally("thin",top==result)
        else:
            tally("rich",top==result)
        from comparison import market
        price_probs=market(r.get("odds"))
        if price_probs:
            upset=price_probs[LABELS.index(result)]<.25
            flag="冷门风险" in r["tags"]
            if upset:
                tally("cold_recall",flag)
            if flag:
                tally("cold",upset)
    return dict(stats)
