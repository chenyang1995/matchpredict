"""Paired, pre-kickoff forecasts. All probabilities are in home/draw/away order."""
from collections import Counter
from datetime import datetime, timedelta
from itertools import combinations
from math import exp
from statistics import mean, median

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


def external_book_vectors(book_odds):
    """The pipeline supplies provenance-checked independent books; no official odds fallback."""
    return [v for b in (book_odds or {}).get("books", []) if isinstance(b,dict) and (v:=market(b))]


def external_market(book_odds):
    books=external_book_vectors(book_odds)
    if len(books)<2:
        return None
    return normalized([median(col) for col in zip(*books)])


def forecast(base, row, profiles, *, include_validation=False):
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
    books = external_book_vectors(row.get("book_odds"))
    prices = external_market(row.get("book_odds"))
    favorite = None
    spread = 0
    if prices:
        favorite = prices.index(max(prices))
        spread = max(max(col)-min(col) for col in zip(*books))
        weight = max(.4, 1 - 4 * spread)
        parts["市场"] = normalized([max(.001, (1-weight)*base[i] + weight*prices[i]) for i in range(3)])
        notes.append(f"外部市场热门{LABELS[favorite]}，较实力模型高{(prices[favorite]-base[favorite])*100:+.1f}个百分点")
        notes.append(f"{len(books)}家外部报价去水后最大极差 {spread:.1%}")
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
    result = {"prob": probs, "tags": tags, "gap": round(100*gap,1), "missing": missing, "notes": notes}
    if include_validation:
        # Exact pre-kickoff derived vectors, no raw bookmaker quotes or identifiers.
        # Research evidence only: never changes production scoring, tags or qualification.
        research_parts = dict(parts)
        status = {name: ("observed" if name in parts else "missing") for name in WEIGHTS}
        if "阵容" in parts and not all(p.get("confirmed") for p in profiles):
            status["阵容"] = "partial"
        # Both teams explicitly marked none by the survival calculation = known neutral,
        # unlike unavailable standings. Replacing the fallback with the identical base
        # only in the shadow snapshot preserves exact production probabilities.
        if all(needs.get(side) == "none" for side in ("home", "away")):
            research_parts["战意"] = base
            status["战意"] = "known_neutral"
        elif "战意" in parts and any(needs.get(side) not in ("none","must_win","must_draw","doomed") for side in ("home","away")):
            status["战意"] = "partial"
        result["validation_features"] = {
            "schema": "seven-shadow-v1",
            "vectors": {name: [round(float(v), 9) for v in vector] for name, vector in research_parts.items()},
            "weights": WEIGHTS.copy(),
            "observed": list(research_parts),
            "coverage_status": status,
            "market_reference": [round(float(v), 9) for v in prices] if prices else None,
            "market_spread": round(float(spread), 9) if prices else None,
        }
    return result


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
    test = forecast(base, row, profiles, include_validation=True)
    analysis=dict(row.get("analysis") or {})
    if analysis:
        analysis["draw"]=round(100*test["prob"][1],1)
        analysis["draw_alert"]="防平" in test["tags"] or analysis["draw"]>=25
    from research_refresh import inputs as research_inputs
    revision = research_inputs(row)
    return {**{k: row.get(k) for k in ("api_fixture_id","home","away","kickoff","league","odds","analysis","handicap","match_no","cutoff","quote_at","sale_source_at","official_match_id","sale_verified","research_epoch","epoch_started_at")},
            "research_profile_key":revision["profile_key"], "research_input_revision":revision["input_revision"], "research_lineup_revision":revision["lineup_revision"],
            "analysis":analysis, "at": now.isoformat(timespec="seconds"),
            "new": test.pop("prob"), "profiles": profiles, "performance":performance(profiles),
            "model_pick":LABELS[base.index(max(base))],
            "market_pick":LABELS[ext.index(max(ext))] if (ext:=external_market(row.get("book_odds"))) else None,
            "market_direction_source":"external_independent_devig_median_v2",
            "external_market_evidence":row.get("external_market_evidence"),
            **test}


def production(row, lock, profiles, now=None):
    from research_refresh import inputs
    from sale_fresh import fresh_sale, strict_time
    if now is None or row.get("base_budget_interrupted") or not row.get("pick") or not row.get("model_points") or not lock or not fresh_sale(row,now):return {}
    if lock.get("version")!=150 or lock.get("research_input_revision")!=inputs(row)["input_revision"] or lock.get("kickoff")!=row["kickoff"] or lock.get("cutoff")!=row.get("cutoff") or lock.get("result") or lock.get("void"):return {}
    at=strict_time(lock.get("at"))
    if not at or at>now or now-at>timedelta(minutes=15):return {}
    # Do not attach current scores to a lock created from different inputs.
    return lock


def capture_priority(row, fixture, prior, now):
    """Oldest genuine lock first, with imminent sale closures protected.
    Scheduling only: this does not affect the prediction or display rank.
    """
    from sale_fresh import strict_time
    fid=(fixture or {}).get("fixture",{}).get("id")
    old=prior.get(fid) or {}
    at=strict_time(old.get("at"))
    cut=strict_time(row.get("cutoff"))
    far=now+timedelta(days=3650)
    imminent=bool(cut and now<cut<=now+timedelta(minutes=90))
    # Unmatched games cannot consume a seven-dimensional slot.
    # Among urgent games prioritize closing time; elsewhere never/oldest first.
    return (not bool(fid),not imminent,cut if imminent else now,
            at is not None,at or now-timedelta(days=3650),cut or far,
            str(row.get("match_no") or ""))


class CaptureBudgetExhausted(Exception):
    """Local request/time budget or upstream throttling interrupted a collection."""


def capture_session():
    return {"blocked":False}


def capture(rows, history, fixtures, now, request, clock, *, session=None):
    from sale_fresh import fresh_sale, strict_time
    from external_quote_audit import ready as quote_ready
    saved = history.setdefault("comparison", [])
    revisions = history.setdefault("comparison_revisions", [])
    seen = {p["api_fixture_id"]:p for p in saved+revisions}
    by_id = {f["fixture"]["id"]: f for f in fixtures}
    session=capture_session() if session is None else session
    if session["blocked"]:return

    def get(path):
        # Freshness/cutoff is the actual per-fixture time boundary, not a
        # separate arbitrary scan timer or request count.
        if session["blocked"] or not fresh_sale(row,clock()) or ('external_quote_audit' in row and not quote_ready(row.get('external_quote_audit'),clock())):
            raise CaptureBudgetExhausted()
        try:
            data = request(path)
        except (OSError, ValueError, TypeError):
            return []
        # A scheduler refusal is not an empty upstream feature response.
        # Never seal a partial profile whose collection was interrupted.
        if data.get("_local_budget") or data.get("_status")==429 or (data.get("errors") and "limit" in str(data["errors"]).lower()):
            session["blocked"]=True
            raise CaptureBudgetExhausted()
        return data.get("response") or []

    for row in sorted(rows,key=lambda r:capture_priority(r,by_id.get(r.get("api_fixture_id")),seen,now)):
        if session["blocked"]:break
        fid = row.get("api_fixture_id")
        if not fid or row.get("base_budget_interrupted") or not row.get("model_points") or fid not in by_id or not fresh_sale(row,clock()) or ('external_quote_audit' in row and not quote_ready(row.get('external_quote_audit'),clock())):
            continue
        status = (by_id[fid]["fixture"].get("status") or {}).get("short")
        if status and status != "NS":continue
        when = strict_time(row.get("kickoff"))
        if when is None or not fresh_sale(row,clock()):continue
        previous=seen.get(fid)
        if previous and production(row,previous,None,clock()):continue
        try:
            profiles = collect(by_id[fid], row, get, when)
            stamp = clock()
            if not fresh_sale(row,stamp) or ('external_quote_audit' in row and not quote_ready(row.get('external_quote_audit'),stamp)):
                continue
            local = row.get("_profiles") or [{},{}]
            profiles = [{**a,**b} for a,b in zip(local,profiles)]
            pair=dict(make_pair(row, profiles, stamp),batch=now.isoformat(timespec="seconds"),version=150,locked_at=stamp.isoformat(timespec="seconds"))
            pair.update(forecast_at=pair["at"],forecast_version=150,forecast_revision=pair["research_input_revision"])
            (revisions if fid in seen else saved).append(pair)
            seen[fid]=pair
        except CaptureBudgetExhausted:
            if session["blocked"]:break
            continue
        except (ValueError, TypeError, KeyError, OSError, IndexError, AttributeError) as exc:
            print("comparison skipped", fid, type(exc).__name__)


def publish(history):
    from sale_fresh import valid_lock
    rows = [r for r in history.get("comparison",[]) if valid_lock(r) and (not r.get("result") or r.get("official_confirmation") is True)]
    return {"recent": [{k:v for k,v in r.items() if k!="validation_features"} for r in rows[-30:][::-1]]}
