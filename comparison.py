"""Paired, pre-kickoff forecasts. All probabilities are in home/draw/away order."""
from collections import Counter
from datetime import datetime, timedelta
from time import monotonic
from itertools import combinations
from math import exp
from statistics import mean

LABELS = ("主胜", "平", "客胜")
PRICES = ("home", "draw", "away")
WEIGHTS = {"实力": .25, "机会": .20, "阵容": .15, "市场": .15,
           "战意": .10, "状态": .10, "环境": .05}


def normalized(values):
    total = sum(values)
    return [x / total for x in values]


def market(odds):
    if odds and all(odds.get(k) and odds[k] > 1 for k in PRICES):
        return normalized([1 / odds[k] for k in PRICES])


def clip(value):
    return max(-1, min(1, value))


def tilt(base, edge=0, draw=0):
    return normalized([base[0] * exp(edge), base[1] * exp(draw), base[2] * exp(-edge)])


def side_block(rows, team):
    return next((r for r in rows or [] if r["team"]["id"] == team), {})


def starters(block):
    return {p["player"]["id"]: p["player"].get("pos") for p in block.get("startXI", [])
            if p["player"].get("id")}


def profile(team, games, lineup, kickoff, missing, clubs, coach_days):
    """Use completed fixtures only. Missing xG stays missing even on a win."""
    starts, defenses, chances, goals, results, dates = [], [], [], [], [], []
    contributions, shared = Counter(), Counter()
    names = {}
    bench = Counter()
    shots=[]
    for game in games:
        side = "home" if game["teams"]["home"]["id"] == team else "away"
        if game["teams"][side]["id"] != team:
            continue
        other = "away" if side == "home" else "home"
        scored = game["goals"][side]
        results.append(clip(scored - game["goals"][other]))
        dates.append(datetime.fromisoformat(game["fixture"]["date"]))
        stats = side_block(game.get("statistics"), team).get("statistics", [])
        xg = next((x["value"] for x in stats if x["type"] in ("expected_goals", "Expected Goals")), None)
        if xg is not None:
            try:
                chances.append(float(xg))
                goals.append(scored)
            except ValueError:
                pass
        shot_map={x["type"]:x.get("value") for x in stats}
        if shot_map.get("Total Shots") and shot_map.get("Shots on Goal") is not None:
            shots.append((shot_map["Total Shots"],shot_map["Shots on Goal"],scored))
        xi = starters(side_block(game.get("lineups"), team))
        if len(xi) == 11:
            starts.append(set(xi))
            defenses.append({i for i in xi if xi[i] in ("D", "G")})
        minutes = {}
        for player in side_block(game.get("players"), team).get("players", []):
            pid = player["player"].get("id")
            if not pid or not player.get("statistics"):
                continue
            names[pid] = player["player"].get("name") or str(pid)
            stat = player["statistics"][0]
            if stat.get("games",{}).get("substitute") and (stat.get("games",{}).get("minutes") or 0)>0:
                bench[pid]+=1
            production = stat.get("goals") or {}
            contributions[pid] += (production.get("total") or 0) + .7 * (production.get("assists") or 0)
            contributions[pid] += .12 * ((stat.get("passes") or {}).get("key") or 0)
            if pid in xi:
                minutes[pid] = min(90, (stat.get("games") or {}).get("minutes") or 0)
        for pair in combinations(sorted(minutes), 2):
            shared[pair] += min(minutes[i] for i in pair)
    current = starters(lineup)
    confirmed = len(current) == 11
    out = set(contributions) - set(current) if confirmed else set(missing)
    result = {"games": len(results), "confirmed": confirmed, "coach_days": coach_days}
    if dates:
        result["rest"] = round((kickoff - max(dates)).total_seconds() / 86400, 1)
    if len(results) >= 3:
        result["form"] = mean(results)
    if len(shots)>=3:
        attempts=sum(x[0] for x in shots)
        result.update(on_target=round(mean(x[1] for x in shots),2),
                      conversion=round(sum(x[2] for x in shots)/attempts,3))
    if len(chances) >= 3:
        result.update(xg=round(mean(chances), 2), goals=round(mean(goals), 2), samples=len(chances))
    if sum(contributions.values()) and (confirmed or missing):
        result["absent"] = [dict(name=names[i],share=round(100*v/sum(contributions.values()),1))
                            for i,v in contributions.most_common() if i in out and v>0][:3]
        if confirmed:
            result["promoted"] = [names[i] for i in bench if i in current and bench[i]>=2]
        result["lost"] = round(sum(contributions[i] for i in out) / sum(contributions.values()), 3)
    if confirmed and starts:
        result["rotation"] = 11 - len(set(current) & starts[0])
        result["continuity"] = round(mean(len(set(current) & s) / 11 for s in starts), 3)
        defense = {i for i in current if current[i] in ("D", "G")}
        if defense and all(defenses):
            result["defense"] = round(mean(len(defense & s) / len(defense | s) for s in defenses), 3)
        if shared:
            result["minutes"] = round(mean(shared[pair] for pair in combinations(sorted(current), 2)))
        if clubs and all(i in clubs for i in current):
            result["pairs"] = sum(clubs[i] == clubs[j] for i, j in combinations(current, 2))
    return result


def collect(fixture, row, get, kickoff):
    profiles = []
    lineups = row.get("_lineups") or get("/fixtures/lineups?fixture=" + str(row["api_fixture_id"]))
    for side in ("home", "away"):
        team = fixture["teams"][side]["id"]
        latest = get(f"/fixtures?team={team}&last=8")
        prior = [r for r in latest if r["fixture"]["status"]["short"] == "FT"
                 and datetime.fromisoformat(r["fixture"]["date"]) < kickoff]
        ids = [str(g["fixture"]["id"]) for g in sorted(prior, key=lambda g: g["fixture"]["date"], reverse=True)[:5]]
        games = get("/fixtures?ids=" + "-".join(ids)) if ids else []
        games = sorted([g for g in games if str(g["fixture"]["id"]) in ids and g["fixture"]["status"]["short"] == "FT"],
                       key=lambda g: g["fixture"]["date"], reverse=True)
        lineup = side_block(lineups, team)
        coach = (lineup.get("coach") or {}).get("id")
        tenure = None
        if coach:
            for data in get(f"/coachs?id={coach}"):
                for job in data.get("career") or []:
                    if job["team"]["id"] == team and not job.get("end") and job.get("start"):
                        days = (kickoff.date() - datetime.fromisoformat(job["start"]).date()).days
                        if days >= 0:
                            tenure = days
        clubs = {}
        if lineup and fixture["league"].get("country") == "World":
            info = get(f"/teams?id={team}")
            if info and info[0]["team"].get("national"):
                for pid in starters(lineup):
                    for entry in get(f"/players/teams?player={pid}"):
                        club = entry["team"]
                        if club.get("national") is False and kickoff.year in entry.get("seasons", []):
                            clubs[pid] = club["id"]
                            break
        profiles.append(profile(team, games, lineup, kickoff, row.get("_missing", {}).get(side, []), clubs, tenure))
    return profiles


def chemistry(p):
    terms = []
    if "continuity" in p:
        terms.extend([p["continuity"] - .65, (.3 - p["rotation"] / 11)])
    if "defense" in p:
        terms.append(p["defense"] - .6)
    if "minutes" in p:
        terms.append(p["minutes"] / (90 * p["games"]) - .45)
    if "pairs" in p:
        terms.append(min(.4, p["pairs"] / 20))
    if p.get("coach_days") is not None and p["coach_days"] < 30:
        terms.append(-.2)
    return (mean(terms) if terms else 0) - p.get("lost", 0)


def forecast(base, row, profiles):
    home, away = profiles
    parts = {"实力": base}
    notes = []
    if all("xg" in p for p in profiles):
        def quality(p):
            return p["xg"] - .5 * (p["goals"] - p["xg"])
        parts["机会"] = tilt(base, .55 * clip(quality(home) - quality(away)),
                            .3 * clip(2.4 - home["xg"] - away["xg"]))
    if any(p.get("confirmed") or "lost" in p or p.get("coach_days") is not None for p in profiles):
        parts["阵容"] = tilt(base, .65 * clip(chemistry(home) - chemistry(away)))
    prices = market(row.get("odds"))
    opening = market(row.get("_opening"))
    books = [market(b) for b in (row.get("book_odds") or {}).get("books", [])]
    books = [b for b in books if b]
    favorite = None
    if prices:
        favorite = prices.index(max(prices))
        spread = max(b[favorite] for b in books) - min(b[favorite] for b in books) if len(books) > 1 else 0
        consensus = [mean(col) for col in zip(prices, *books)]
        weight = max(.4, 1 - 4 * spread)
        parts["市场"] = normalized([max(.001, (1-weight)*base[i] + weight*consensus[i]
                                       + (.25*(prices[i]-opening[i]) if opening else 0)) for i in range(3)])
        notes.append(f"市场热门{LABELS[favorite]}，较实力模型高{(prices[favorite]-base[favorite])*100:+.1f}个百分点")
        if opening:
            notes.append(f"首次记录至当前 {opening[favorite]:.1%} → {prices[favorite]:.1%}")
        if len(books) > 1:
            notes.append(f"{len(books)}家公司概率极差 {spread:.1%}")
    needs = row.get("_needs") or {}
    both = all(needs.get(s) == "must_draw" for s in ("home","away"))
    if any(v in ("must_win","must_draw","doomed") for v in needs.values()):
        urgency = {"must_win": .18, "doomed": -.15}
        parts["战意"] = tilt(base, urgency.get(needs.get("home"),0)-urgency.get(needs.get("away"),0), .4 if both else 0)
    if all("form" in p for p in profiles):
        parts["状态"] = tilt(base, .35 * clip(home["form"] - away["form"]))
    if all("rest" in p for p in profiles) or row.get("_harsh"):
        fatigue = int(away.get("rest", 7) < 3) - int(home.get("rest", 7) < 3)
        parts["环境"] = tilt(base, .3 * fatigue, .25 if row.get("_harsh") else 0)
    # Missing dimensions contribute the baseline, never invented measurements.
    probs = [sum(w * parts.get(name, base)[i] for name,w in WEIGHTS.items()) for i in range(3)]
    ranked = sorted(range(3), key=probs.__getitem__, reverse=True)
    gap = probs[ranked[0]] - probs[ranked[1]]
    tags = ["明确方向" if gap >= .12 else "模糊方向"]
    low = all(p.get("xg", 99) < 1.25 for p in profiles)
    if both or (abs(probs[0]-probs[2]) < .15 and (low or probs[1] >= .28)):
        tags.append("防平")
    if "防平" not in tags and (probs[1]>=.30 or (probs[1]>=.24 and gap<.10 and low)):
        tags.append("防平")
    if favorite in (0,2):
        fav = profiles[favorite//2]
        if ranked[0]!=favorite or prices[favorite]-probs[favorite] >= .1 or fav.get("lost",0) >= .3 or fav.get("rest",7) < 3 or fav.get("goals",0)-fav.get("xg",0) > .7:
            tags.append("冷门风险")
    missing = [name for name in WEIGHTS if name not in parts]
    if len(parts) < 5 or not all(p.get("confirmed") for p in profiles):
        tags[0] = "数据不足"
        if gap < .12:
            tags.append("模糊方向")
    if len(books)>1 and prices and spread>.08:
        tags.append("报价分歧")
    return {"prob": probs, "tags": tags, "gap": round(100*gap,1), "missing": missing, "notes": notes}


def performance(profiles):
    """Third view with no odds, handicap or Dixon-Coles inputs. Abstain on conflict."""
    home,away=profiles
    signals=[]
    risks=[]
    for field,threshold,name in (("xg",.3,"机会质量"),("on_target",1,"射正"),("form",.3,"近况")):
        if field in home and field in away:
            diff=home[field]-away[field]
            signals.append((name,1 if diff>threshold else -1 if diff < -threshold else 0))
    for team,p in zip(("主队","客队"),profiles):
        for flag,note in ((p.get("lost",0)>=.25,"缺少主要进攻贡献者"),
                          (p.get("defense",1)<.6,"防线变动较大"),
                          (p.get("rest",7)<3,"休息不足三天"),
                          (p.get("goals",0)-p.get("xg",10)>.7,"进球明显高于机会质量"),
                          (p.get("rotation",0)>=5,"首发大幅轮换")):
            if flag:
                risks.append(team+note)
    directions={n for _,n in signals if n}
    pick="资料不足" if len(signals)<2 else "分歧" if len(directions)>1 else "接近" if not directions else "主胜" if 1 in directions else "客胜"
    if pick in ("主胜","客胜") and any(r.startswith(pick[0]) for r in risks):
        pick="需复核"
    return dict(pick=pick,signals=signals,risks=risks)


def make_pair(row, profiles, now):
    base = normalized([row["model_points"][k] for k in LABELS])
    test = forecast(base, row, profiles)
    old = normalized([row["points"][k] for k in LABELS])
    analysis=dict(row.get("analysis") or {})
    if analysis:
        analysis["draw"]=round(100*test["prob"][1],1)
        analysis["draw_alert"]="防平" in test["tags"] or (analysis["draw"]>=25 and len(analysis.get("reasons",[]))>=2)
    return {**{k: row.get(k) for k in ("api_fixture_id","home","away","kickoff","league","odds","analysis","handicap")},
            "analysis":analysis, "at": now.isoformat(timespec="seconds"), "old": old, "old_pick": row.get("pick"),
            "new": test.pop("prob"), "profiles": profiles, "performance":performance(profiles),
            "model_pick":LABELS[base.index(max(base))],
            "market_pick":max(row["market_points"],key=row["market_points"].get) if row.get("market_points") else None,
            **test}


def production(row, lock, profiles):
    """Use the exact seven-dimensional prediction from the pre-game lock when available."""
    if not row.get("pick") or not row.get("model_points"):
        return {}
    if lock and lock.get("kickoff")==row["kickoff"] and not lock.get("result") and not lock.get("void"):
        return lock
    base = normalized([row["model_points"][k] for k in LABELS])
    profiles = profiles or [{},{}]
    test = forecast(base,row,profiles)
    test["new"] = test.pop("prob")
    test["performance"] = performance(profiles)
    return test


def capture(rows, history, fixtures, now, request, clock):
    saved = history.setdefault("comparison", [])
    seen = {p["api_fixture_id"] for p in saved}
    by_id = {f["fixture"]["id"]: f for f in fixtures}
    budget = 40
    deadline = monotonic() + 120

    def get(path):
        nonlocal budget
        if budget <= 0 or monotonic() >= deadline:
            return []
        budget -= 1
        try:
            data = request(path)
            if int(data.get("_remaining", 10000)) < 250:
                budget = 0
            return data.get("response") or []
        except (OSError, ValueError, TypeError):
            return []

    for row in sorted(rows, key=lambda r: (not bool((r.get("analysis") or {}).get("draw_alert")
                                                   or r.get("agree") is False or "缺阵" in (r.get("injury") or "")),
                                           r["kickoff"])):
        if budget<=0 or monotonic()>=deadline:
            break
        fid = row.get("api_fixture_id")
        if not fid or fid in seen or not row.get("model_points") or fid not in by_id or row.get("started"):
            continue
        status = (by_id[fid]["fixture"].get("status") or {}).get("short")
        if status and status != "NS":
            continue
        when = datetime.fromisoformat(row["kickoff"]).replace(tzinfo=now.tzinfo)
        if not now < when <= now + timedelta(minutes=90):
            continue
        try:
            profiles = collect(by_id[fid], row, get, when)
            stamp = clock()
            if stamp >= when:
                continue
            local = row.get("_profiles") or [{},{}]
            profiles = [{**a,**b} for a,b in zip(local,profiles)]
            saved.append(dict(make_pair(row, profiles, stamp),batch=now.isoformat(timespec="seconds"),version=91))
            seen.add(fid)
        except (ValueError, TypeError, KeyError, OSError, IndexError, AttributeError) as exc:
            print("comparison skipped", fid, type(exc).__name__)


def summary(rows):
    finished = [p for p in rows if p.get("result") in LABELS]
    output = {"count": len(finished)}
    for key in ("old", "new"):
        single = dual = draws = draw_hits = surprises = caught = stakes = 0
        profit = error = dual_cost = dual_return = 0
        buckets = {}
        for p in finished:
            y = LABELS.index(p["result"])
            probs = p[key]
            ranks = sorted(range(3), key=probs.__getitem__, reverse=True)
            if key == "old" and p.get("old_pick"):
                ranks = [LABELS.index(label) for label in p["old_pick"]]
            single += ranks[0] == y
            dual += y in ranks[:2]
            error += sum((prob - int(i == y))**2 for i, prob in enumerate(probs))
            if y == 1:
                draws += 1
                draw_hits += ranks[0] == y
            prices = market(p.get("odds"))
            if prices:
                if prices[y] < .25:
                    surprises += 1
                    caught += ranks[0] == y
                if len(ranks)>=2:
                    dual_cost += 20
                    if y in ranks[:2]:
                        dual_return += 10*p["odds"][PRICES[y]]
                bucket=buckets.setdefault(LABELS[ranks[0]],dict(n=0,hits=0,actual=0))
                bucket["n"]+=1
                bucket["hits"]+=int(ranks[0]==y)
                stakes += 1
                profit += 10 * ((p["odds"][PRICES[y]] if ranks[0] == y else 0) - 1)
        for label in LABELS:
            buckets.setdefault(label,dict(n=0,hits=0))["actual"]=sum(p["result"]==label and bool(market(p.get("odds"))) for p in finished)
        output[key] = dict(bias=buckets,dual_cost=dual_cost,dual_return=round(dual_return,2),
                           dual_net=round(dual_return-dual_cost,2),single=single, dual=dual, draws=draws, draw_hits=draw_hits,
                           surprises=surprises, caught=caught, stakes=stakes,
                           profit=round(profit, 2), brier=round(error/len(finished), 4) if finished else None)
    return output


def publish(history):
    rows = history.get("comparison") or []
    return {**summary(rows), "recent": rows[-30:][::-1]}
