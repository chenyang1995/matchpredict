"""Independent API-Football pre-match observations. Never used to generate picks.

Only normalized prediction values are archived, not the response body or credentials.
The provider's goals fields are thresholds, not exact predicted scorelines.
"""
from datetime import datetime, timedelta
import math
import re

FIELDS = ("home", "draw", "away")
MAX_PER_SCAN = 12


def percent(value):
    try:
        number = float(str(value).strip().removesuffix("%"))
        return number if math.isfinite(number) and 0 <= number <= 100 else None
    except (TypeError, ValueError):
        return None


def threshold(value):
    # Per provider documentation: -2.5 means under 2.5, +2.5 over 2.5.
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"([+-])(\d{1,2}(?:\.\d)?)", value.strip())
    if not match:
        return None
    number = float(match.group(2))
    if number <= 0 or number > 20:
        return None
    return {"side": "under" if match.group(1) == "-" else "over", "value": number}


def normalize(payload):
    if payload.get("_status") != 200 or payload.get("errors"):
        return None
    rows = payload.get("response")
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return None
    p = rows[0].get("predictions")
    if not isinstance(p, dict):
        return None
    raw = p.get("percent") or {}
    probs = {k: percent(raw.get(k)) for k in FIELDS} if isinstance(raw, dict) else {}
    if not probs or any(v is None for v in probs.values()) or not 98 <= sum(probs.values()) <= 102:
        probs = None
    goals = p.get("goals") or {}
    limits = {side: threshold(goals.get(side)) for side in ("home", "away")} if isinstance(goals, dict) else {}
    total = threshold(p.get("under_over"))
    if not probs and not total and not any(limits.values()):
        return None
    return {"probabilities": probs, "total_goals": total, "team_goals": limits}


def capture(history, rows, api_get, key, now, can_request=lambda: True, limit=MAX_PER_SCAN):
    """Fetch at most once after a successful response and always before kickoff."""
    records = history.setdefault("api_predictions", [])
    saved = {str(r.get("api_fixture_id")) for r in records}
    candidates = {}
    stamp = now()
    for row in rows:
        fid = str(row.get("api_fixture_id") or "")
        if not re.fullmatch(r"[1-9]\d*", fid) or fid in saved or row.get("started") or row.get("void") or row.get("result"):
            continue
        try:
            kick = datetime.strptime(row["kickoff"], "%Y-%m-%d %H:%M").replace(tzinfo=stamp.tzinfo)
        except (KeyError, TypeError, ValueError):
            continue
        if stamp < kick <= stamp + timedelta(hours=24):
            candidates[fid] = (kick, row)
    stats = {"attempted": 0, "captured": 0, "eligible": len(candidates)}
    if not key:
        return stats
    for fid, (kick, row) in sorted(candidates.items(), key=lambda item: item[1][0]):
        if stats["attempted"] >= limit or not can_request():
            break
        if now() >= kick:
            continue
        stats["attempted"] += 1
        try:
            payload = api_get(f"/predictions?fixture={fid}", key)
            if payload.get("_status") in (429, 401, 403):
                break
            data = normalize(payload)
        except (OSError, ValueError, TypeError, AttributeError):
            continue
        captured = now()
        if not data or captured >= kick:
            continue
        our = row.get("analysis") or {}
        picks = row.get("single_pick") or []
        records.append({
            "api_fixture_id": int(fid), "match_no": row.get("match_no"),
            "kickoff": row["kickoff"], "home": row.get("home"), "away": row.get("away"),
            "captured_at": captured.isoformat(), "source": "API-Football /predictions",
            **data, "local_direction": picks[0] if picks else None,
            "local_goal_span": our.get("span"),
        })
        saved.add(fid)
        stats["captured"] += 1
    return stats


def report(history):
    records = history.get("api_predictions") or []
    results = {}
    for row in history.get("draws") or []:
        if row.get("api_fixture_id") and (row.get("void") or re.fullmatch(r"\d+:\d+", str(row.get("score") or ""))):
            results[str(row["api_fixture_id"])] = row
    out = {"saved": len(records), "settled": 0, "void": 0,
           "direction": {"hits": 0, "count": 0},
           "local_direction_same_games": {"hits": 0, "count": 0},
           "total": {"hits": 0, "count": 0},
           "home_goals": {"hits": 0, "count": 0},
           "away_goals": {"hits": 0, "count": 0}}
    def add(label, yes):
        out[label]["count"] += 1
        out[label]["hits"] += int(yes)
    def check(label, limit, actual):
        if limit and actual != limit["value"]:
            add(label, actual < limit["value"] if limit["side"] == "under" else actual > limit["value"])
    for record in records:
        result = results.get(str(record["api_fixture_id"]))
        if not result:
            continue
        if result.get("void"):
            out["void"] += 1
            continue
        home, away = map(int, result["score"].split(":"))
        out["settled"] += 1
        actual = "home" if home > away else "away" if away > home else "draw"
        probs = record.get("probabilities")
        if probs:
            top = [k for k in FIELDS if probs[k] == max(probs.values())]
            if len(top) == 1:
                add("direction", top[0] == actual)
                our = record.get("local_direction")
                if our in ("主胜", "平", "客胜"):
                    add("local_direction_same_games", our == {"home": "主胜", "draw": "平", "away": "客胜"}[actual])
        check("total", record.get("total_goals"), home + away)
        team = record.get("team_goals") or {}
        check("home_goals", team.get("home"), home)
        check("away_goals", team.get("away"), away)
    out["pending"] = out["saved"] - out["settled"] - out["void"]
    return out
