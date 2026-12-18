#!/usr/bin/env python3
"""Walk-forward check of the live direction rule on finished matches.

Uses the same Dixon-Coles fit as pipeline.py: attack, defence, home and rho
from earlier matches in that league only. Odds are a sharp book (Pinnacle,
else Bet365, else the first 1X2 price), not 体彩. The key stays in the
environment and is not written out.
"""
from __future__ import annotations

import json
import math
import os
from collections import defaultdict
from datetime import datetime, timezone

import pipeline as mp

# 体彩 2026-08-01 至 2026-12-18 开奖 495 场里，联赛场次最多的是
# 意甲、英超、西甲、德甲、欧冠、法甲、日职、英冠、荷甲、葡超、韩K。
# 欧国联在这段国际比赛日偏多，不拿来当每周 2串1 的样本。
# 这里用能凑满约 1000 场完场的联赛：五大 + 日职 + 韩K + 英冠 + 荷甲 + 葡超。
LEAGUES = {
    39: "英超", 140: "西甲", 135: "意甲", 78: "德甲", 61: "法甲",
    98: "日职", 292: "韩K", 40: "英冠", 88: "荷甲", 94: "葡超",
}
SEASONS = (2025, 2026)
RECENT_FROM = datetime(2025, 8, 1, tzinfo=timezone.utc)
RECENT_N = 1000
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


def fitted_lambdas(by_league, fits, league_id, when, home_id, away_id):
    """Fit this league on matches already played, once per day."""
    day = when.astimezone(timezone.utc).date().isoformat()
    token = f"{league_id}-{day}"
    if token not in fits:
        rows = []
        for item in by_league.get(league_id) or []:
            played = kickoff(item)
            if not played or played >= when:
                continue
            teams = item.get("teams") or {}
            goals = item.get("goals") or {}
            rows.append((
                (teams.get("home") or {}).get("id"),
                (teams.get("away") or {}).get("id"),
                goals.get("home"),
                goals.get("away"),
                played,
            ))
        fits[token] = mp.fit_dixon_coles(rows, when)
    return mp.lambdas_from_fit(fits[token], home_id, away_id)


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
    by_league = defaultdict(list)
    for fixture in fixtures:
        if not finished(fixture) or not kickoff(fixture):
            continue
        league_id = ((fixture.get("league") or {}).get("id"))
        if league_id:
            by_league[league_id].append(fixture)
    fits = {}

    odds_by_id = {}
    odds_book = ""

    skipped = 0
    records = []
    for fixture in fixtures:
        when = kickoff(fixture)
        actual = outcome(fixture)
        teams = fixture.get("teams") or {}
        home_id = (teams.get("home") or {}).get("id")
        away_id = (teams.get("away") or {}).get("id")
        if not when or not actual or not home_id or not away_id:
            continue
        league_id = ((fixture.get("league") or {}).get("id"))
        got = fitted_lambdas(by_league, fits, league_id, when, home_id, away_id)
        if not got:
            skipped += 1
            continue
        lam_h, lam_a, rho = got
        model = mp.score_matrix(lam_h, lam_a, rho)
        if not model:
            skipped += 1
            continue
        model_points = mp.to_points(model)
        prices = odds_by_id.get((fixture.get("fixture") or {}).get("id"))
        market = mp.devig(prices) if prices else None
        market_points = mp.to_points(market) if market else None
        blended = mp.to_points(mp.blend_triple(model, market)) if market else None
        records.append({
            "when": when,
            "actual": actual,
            "model": model_points,
            "market": market_points,
            "blend": blended,
        })

    def slice_report(rows):
        model_all = empty_bucket()
        model_gate = empty_bucket()
        market_all = empty_bucket()
        blend_all = empty_bucket()
        listed = empty_bucket()
        baseline = empty_bucket()
        disagree = 0
        single_cuts = {cut: {"n": 0, "hit": 0, "stated": 0} for cut in (0, 55, 60, 65, 70)}
        for row in rows:
            add(model_all, row["model"], row["actual"])
            if sum(row["model"][name] for name in mp.top_two(row["model"])) >= 70:
                add(model_gate, row["model"], row["actual"])
            top = mp.top_two(row["model"])[0]
            stated = row["model"][top]
            hit = int(row["actual"] == top)
            for cut, bucket in single_cuts.items():
                if stated >= cut:
                    bucket["n"] += 1
                    bucket["hit"] += hit
                    bucket["stated"] += stated
            add(baseline, {"主胜": 46, "平": 27, "客胜": 27}, row["actual"])
            if not row["market"] or not row["blend"]:
                continue
            add(market_all, row["market"], row["actual"])
            add(blend_all, row["blend"], row["actual"])
            if mp.top_two(row["model"])[0] != mp.top_two(row["market"])[0]:
                disagree += 1
                continue
            if sum(row["blend"][name] for name in mp.top_two(row["blend"])) >= 70:
                add(listed, row["blend"], row["actual"])
        first = min((row["when"] for row in rows), default=None)
        last = max((row["when"] for row in rows), default=None)
        return {
            "n": len(rows),
            "from": first.date().isoformat() if first else None,
            "to": last.date().isoformat() if last else None,
            "model_only": finish(model_all),
            "model_only_when_top2_at_least_70": finish(model_gate),
            "single_pick": {
                str(cut): {
                    "n": bucket["n"],
                    "hit": round(bucket["hit"] / bucket["n"], 3) if bucket["n"] else None,
                    "mean_stated": round(bucket["stated"] / bucket["n"], 1) if bucket["n"] else None,
                }
                for cut, bucket in single_cuts.items()
            },
            "always_home_or_draw": finish(baseline),
            "with_pinnacle_or_bet365": {
                "market": finish(market_all),
                "blend_20_80": finish(blend_all),
                "listed_agree_and_top2_at_least_70": finish(listed),
                "direction_disagree": disagree,
            },
        }

    records.sort(key=lambda row: row["when"])
    latest = [row for row in records if row["when"] >= RECENT_FROM][-RECENT_N:]

    def grade_proxy(points):
        top = mp.top_two(points)[0]
        single = points[top]
        # agree and stable, no must-win adjustment: the part that currently blocks listings
        return min(100, min(40, round(single * 0.55)) + 25), top, single

    doors = {}
    for door in (45, 48, 50, 52, 55, 60):
        single_hit = dual_hit = n = 0
        for row in latest:
            grade, top, _single = grade_proxy(row["model"])
            if grade < door:
                continue
            n += 1
            single_hit += int(row["actual"] == top)
            dual_hit += int(row["actual"] in mp.top_two(row["model"]))
        doors[str(door)] = {
            "n": n,
            "single_hit": round(single_hit / n, 3) if n else None,
            "dual_hit": round(dual_hit / n, 3) if n else None,
        }
    report = {
        "generated_at": mp.iso(mp.now_cst()),
        "method": "体彩开得最多的联赛，最近约1000场完场。只使用开赛前比赛。综合分按当前公式、不含保级加减分。",
        "sample": {
            "leagues": LEAGUES,
            "finished_fixtures": len(fixtures),
            "scored": len(records),
            "used": len(latest),
            "from": latest[0]["when"].date().isoformat() if latest else None,
            "to": latest[-1]["when"].date().isoformat() if latest else None,
            "skipped_short_history": skipped,
        },
        "latest_1000": slice_report(latest),
        "listing_door": doors,
        "errors": [str(item)[:180] for item in errors],
    }
    mp.save("backtest.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
