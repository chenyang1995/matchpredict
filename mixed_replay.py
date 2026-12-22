"""Pre-match snapshots and equal-stake lottery simulations."""
from collections import defaultdict
from datetime import date
from math import isfinite

MARKETS = ("had", "hhad", "ttg")
STAKE = 100


def key(row):
    return row["kickoff"], row["match_no"]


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
    for market, pool in item.get("lottery_pools", {}).items():
        probs = forecasts.get(market)
        prices = pool["prices"]
        if not probs or len(probs) != len(prices) or not all(isinstance(p,(int,float)) and isfinite(p) and 0<=p<=100 for p in probs) or sum(probs)<=0:
            continue
        line = None
        if market == "hhad":
            try:
                line = int(pool["line"])
            except (ValueError, TypeError, KeyError):
                continue
            if line != analysis.get("line"):
                continue
        order = sorted(range(len(probs)), key=lambda i: (-probs[i],i))
        choices[market] = {**pool,"line":line,"picks":order[:2],"prob":[probs[i] for i in order[:2]]}
    return choices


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
        legs = selection(item,match)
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
            for market,leg in legs.items():
                known[identity]["markets"].setdefault(market,leg)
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
    if market == "ttg":
        actual = min(7,h+a)
    else:
        diff = h-a+(leg["line"] if market=="hhad" else 0)
        actual = 0 if diff>0 else 1 if diff==0 else 2
    return leg["prices"][actual]/width if actual in leg["picks"][:width] else 0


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
    combo = {(0,0): [1,1,1,1.]}
    for row in day_rows:
        score = outcomes.get(key(row))
        if score == "void":
            continue
        updates = defaultdict(counters)
        for market, leg in row["markets"].items():
            if len(leg["picks"]) < width:
                continue
            factor = leg_return(market,leg,score,width)
            mask = 1 << MARKETS.index(market)
            if leg["single"]:
                add(stats[(1,mask)],mul([1,1,1,1.],factor))
            if leg["combo"]:
                for (size, existing), state in combo.items():
                    if size < 4:
                        add(updates[(size+1,existing|mask)],mul(state,factor))
        for state, values in updates.items():
            add(combo.setdefault(state,counters()),values)
    for (size,mask), values in combo.items():
        if size >= 2:
            add(stats[(size,mask)],values)


def summarize(history, now):
    outcomes = result_index(history)
    report = {}
    for scope in ("open","listed"):
        days = defaultdict(list)
        for row in history.get("mixed_replay", []):
            if row["scope"] == scope and 0 <= (now.date()-date.fromisoformat(row["day"])).days < 15:
                days[row["day"]].append(row)
        rows = [r for games in days.values() for r in games]
        entries = []
        for width in (1,2):
            stats = defaultdict(counters)
            for games in days.values():
                apply_day(games,outcomes,width,stats)
            for (size,mask), (count,done,hit,gross) in sorted(stats.items()):
                if not count:
                    continue
                gross = round(gross * STAKE, 2)
                cost = done * STAKE
                net = round(gross-cost,2)
                entries.append(dict(size=size,markets=[m for i,m in enumerate(MARKETS) if mask & (1<<i)],
                                    width=width,count=count,done=done,hit=hit,cost=cost,gross=gross,
                                    net=net,roi=round(net/cost*100,2) if cost else None))
        report[scope] = dict(fixtures=len(rows),priced=sum(bool(r["markets"]) for r in rows),entries=entries)
    return report


def recommendations(fixtures):
    days = defaultdict(list)
    for row in fixtures:
        days[issue_day(row)].append(row)
    for day, rows in days.items():
        for width in (1,2):
            best = {(0,0):(1.,[])}
            for row in rows:
                next_best = dict(best)
                for market, leg in row["markets"].items():
                    if not leg["combo"] or len(leg["prob"]) < width:
                        continue
                    mask = 1 << MARKETS.index(market)
                    probability = sum(leg["prob"][:width])/100
                    for (size,played), (score,legs) in best.items():
                        state = (size+1,played|mask)
                        if size==4 or score*probability <= next_best.get(state,(0,[]))[0]:
                            continue
                        next_best[state]=(score*probability,legs+[{
                            "match_no":row["match_no"],"kickoff":row["kickoff"],"home":row["home"],"away":row["away"],
                            "market":market,"line":leg["line"],"picks":leg["picks"][:width],
                            "prob":leg["prob"][:width],"prices":leg["prices"]
                        }])
                best=next_best
            for size in (2,3,4):
                options=[value for (n,mask),value in best.items() if n==size and mask.bit_count()>=2]
                if options:
                    score,legs=max(options,key=lambda option:option[0])
                    yield dict(day=day,size=size,width=width,score=round(score*100,1),legs=legs)


def lock_recommendations(board, history, now):
    locked = history.setdefault("mixed_recommendations", [])
    known = {(row["day"],row["size"],row["width"]) for row in locked}
    for row in recommendations(board.get("mixed_fixtures", [])):
        identity = (row["day"],row["size"],row["width"])
        if identity not in known:
            locked.append(dict(row,at=now.isoformat()))
            known.add(identity)
    board["mixed_recommendations"] = [r for r in locked if all(
        leg["kickoff"] > now.strftime("%Y-%m-%d %H:%M") for leg in r["legs"])]


def recommended_rates(history, now):
    outcomes = result_index(history)
    rates = {size:[0,0] for size in (2,3,4)}
    for ticket in history.get("mixed_recommendations", []):
        if not 0 <= (now.date()-date.fromisoformat(ticket["day"])).days < 15:
            continue
        scores = [outcomes.get(key(leg)) for leg in ticket["legs"]]
        if any(score is None or score=="void" for score in scores):
            continue
        rate = rates[ticket["size"]]
        rate[1] += 1
        rate[0] += all(leg_return(leg["market"],leg,score,ticket["width"]) > 0
                       for leg,score in zip(ticket["legs"],scores))
    return rates
