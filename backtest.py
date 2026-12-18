#!/usr/bin/env python3
"""Walk-forward check of the live direction rule on finished matches.

Uses the same Dixon-Coles, Pi blend and 20/80 market mix as pipeline.py.
History for a match is only fixtures played before its kickoff.
Odds are a sharp book (Pinnacle, else Bet365, else the first 1X2 price),
not 体彩. The key stays in the environment and is not written out.
"""
from __future__ import annotations

import json
import math
import os
from collections import defaultdict
from datetime import datetime, timezone

import pipeline as mp

LEAGUES = {39: "英超", 40: "英冠", 78: "德甲", 135: "意甲", 61: "法甲", 94: "葡超"}
SEASONS = (2025, 2026)
ODDS_DATES = (
    "2026-11-22", "2026-11-23", "2026-11-29", "2026-11-30",
    "2026-12-06", "2026-12-07", "2026-12-13", "2026-12-14",
)
PREFERRED_BOOKS = (4, 8)  # Pinnacle, Bet365


def paged(path, key):
    rows = []
    page = 1
    while page <= 40:
        joiner = "&" if "?" in path else "?"
        payload = mp.api_get(f"{path}{joiner}page={page}", key)
        errors = payload.get("errors")
        if errors and page == 1 and "page" in json.dumps(errors).lower():
            payload = mp.api_get(path, key)
            return payload.get("response") or [], payload.get("errors")
        if errors and not payload.get("response"):
            return rows, errors
        rows.extend(payload.get("response") or [])
        total = (payload.get("paging") or {}).get("total") or 1
        if page >= total:
            return rows, None
        page += 1
    return rows, None


def kickoff(fixture):
    raw = ((fixture.get("fixture") or {}).get("date")) or ""
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def finished(fixture):
    return ((fixture.get("fixture") or {}).get("status") or {}).get("short") == "FT"


def outcome(fixture):
    goals = fixture.get("goals") or {}
    home, away = goals.get("home"), goals.get("away")
    if home is None or away is None:
        return None
    if home > away:
        return "主胜"
    if home == away:
        return "平"
    return "客胜"


def prior(index, team_id, when, limit=20):
    rows = index.get(team_id) or []
    chosen = [row for row in rows if kickoff(row) and kickoff(row) < when]
    return chosen[-limit:]


def one_x_two(item):
    books = item.get("bookmakers") or []
    ordered = sorted(books, key=lambda book: PREFERRED_BOOKS.index(book.get("id")) if book.get("id") in PREFERRED_BOOKS else 99)
    for book in ordered:
        for bet in book.get("bets") or []:
            if bet.get("name") not in ("Match Winner", "1x2", "Home/Draw/Away"):
                continue
            found = {}
            for value in bet.get("values") or []:
                label = value.get("value")
                if label in ("Home", "Draw", "Away"):
                    found[label.lower()] = mp.num(value.get("odd"))
            if found.get("home") and found.get("draw") and found.get("away"):
                return found, book.get("name") or ""
    return None, ""


def log_loss(points, actual):
    probability = max(0.01, min(0.99, (points.get(actual) or 0) / 100))
    return -math.log(probability)


def empty_bucket():
    return {"n": 0, "top1": 0, "top2": 0, "log_loss": 0.0, "stated": 0}


def add(bucket, points, actual):
    pick = mp.top_two(points)
    bucket["n"] += 1
    bucket["top1"] += int(actual == pick[0])
    bucket["top2"] += int(actual in pick)
    bucket["log_loss"] += log_loss(points, actual)
    bucket["stated"] += points[pick[0]] + points[pick[1]]


def finish(bucket):
    n = bucket["n"]
    if not n:
        return {"n": 0}
    return {
        "n": n,
        "top1_hit": round(bucket["top1"] / n, 3),
        "top2_hit": round(bucket["top2"] / n, 3),
        "log_loss": round(bucket["log_loss"] / n, 4),
        "mean_stated_top2": round(bucket["stated"] / n, 1),
    }


def main():
    key = (os.environ.get("API_FOOTBALL_KEY") or "").strip()
    if not key:
        raise SystemExit("API_FOOTBALL_KEY missing")
    fixtures = []
    errors = []
    for league_id, name in LEAGUES.items():
        for season in SEASONS:
            rows, err = paged(f"/fixtures?league={league_id}&season={season}&status=FT", key)
            if err:
                errors.append(f"{name} {season}: {err}")
            for row in rows:
                row["_league"] = name
            fixtures.extend(rows)
    index = defaultdict(list)
    for fixture in fixtures:
        if not finished(fixture) or not kickoff(fixture):
            continue
        teams = fixture.get("teams") or {}
        home_id = (teams.get("home") or {}).get("id")
        away_id = (teams.get("away") or {}).get("id")
        if home_id:
            index[home_id].append(fixture)
        if away_id:
            index[away_id].append(fixture)
    for rows in index.values():
        rows.sort(key=lambda item: kickoff(item))

    odds_by_id = {}
    odds_book = ""
    for day in ODDS_DATES:
        rows, err = paged(f"/odds?date={day}", key)
        if err:
            errors.append(f"odds {day}: {err}")
        for item in rows:
            fixture_id = ((item.get("fixture") or {}).get("id"))
            prices, book = one_x_two(item)
            if fixture_id and prices:
                odds_by_id[fixture_id] = prices
                odds_book = odds_book or book

    model_all = empty_bucket()
    model_gate = empty_bucket()
    market_all = empty_bucket()
    blend_all = empty_bucket()
    listed = empty_bucket()
    baseline = empty_bucket()
    by_league = defaultdict(empty_bucket)
    skipped = 0
    with_odds = 0
    disagree = 0

    for fixture in fixtures:
        when = kickoff(fixture)
        actual = outcome(fixture)
        teams = fixture.get("teams") or {}
        home_id = (teams.get("home") or {}).get("id")
        away_id = (teams.get("away") or {}).get("id")
        if not when or not actual or not home_id or not away_id:
            continue
        home = mp.team_strength(prior(index, home_id, when), home_id, when)
        away = mp.team_strength(prior(index, away_id, when), away_id, when)
        if not home or not away:
            skipped += 1
            continue
        lam_h, lam_a = mp.model_lambdas(home, away)
        model = mp.score_matrix(lam_h, lam_a)
        if not model:
            skipped += 1
            continue
        model_points = mp.to_points(model)
        add(model_all, model_points, actual)
        add(by_league[fixture.get("_league") or "其他"], model_points, actual)
        if sum(model_points[name] for name in mp.top_two(model_points)) >= 70:
            add(model_gate, model_points, actual)
        add(baseline, {"主胜": 46, "平": 27, "客胜": 27}, actual)
        prices = odds_by_id.get((fixture.get("fixture") or {}).get("id"))
        if not prices:
            continue
        with_odds += 1
        market = mp.devig(prices)
        if not market:
            continue
        market_points = mp.to_points(market)
        blended = mp.to_points(mp.blend_triple(model, market))
        add(market_all, market_points, actual)
        add(blend_all, blended, actual)
        model_top = mp.top_two(model_points)[0]
        market_top = mp.top_two(market_points)[0]
        if model_top != market_top:
            disagree += 1
            continue
        if sum(blended[name] for name in mp.top_two(blended)) >= 70:
            add(listed, blended, actual)

    report = {
        "generated_at": mp.iso(mp.now_cst()),
        "method": "同一套 Dixon-Coles + Pi，方向 20% 模型 + 80% 去水位赔率。只使用开赛前的完场。",
        "sample": {
            "leagues": LEAGUES,
            "seasons": list(SEASONS),
            "finished_fixtures": len(fixtures),
            "scored": model_all["n"],
            "skipped_short_history": skipped,
            "odds_dates": list(ODDS_DATES),
            "odds_book": odds_book,
            "with_odds": with_odds,
            "direction_disagree": disagree,
        },
        "model_only": finish(model_all),
        "model_only_when_top2_at_least_70": finish(model_gate),
        "always_home_or_draw": finish(baseline),
        "on_matches_with_odds": {
            "market": finish(market_all),
            "blend_20_80": finish(blend_all),
            "listed_agree_and_top2_at_least_70": finish(listed),
        },
        "model_by_league": {name: finish(bucket) for name, bucket in sorted(by_league.items())},
        "errors": [str(item)[:180] for item in errors],
    }
    mp.save("backtest.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
