"""Lock exact-score predictions and settle independent virtual singles."""
from datetime import timedelta
from math import isfinite

from goals import key, price
from mixed_replay import STAKE, issue_day
from sale_fresh import forecast_ready, lock_meta, valid_lock, strict_time, QUOTE_MAX_AGE


def lock(history, board, pools, now):
    records = history.setdefault("score_locks", [])
    recorded = {key(row): row for row in records}
    offers = {key(row): row for row in pools.get("crs", []) if row["pool_single"]}
    stamp = now.strftime("%Y-%m-%d %H:%M")
    for row in [*board.get("primary", []), *board.get("secondary", []), *board.get("board", [])]:
        picks = (row.get("analysis") or {}).get("scores")
        if not forecast_ready(row,now) or not picks or row.get("started") or row.get("void") or row.get("result") or row["kickoff"] <= stamp:
            continue
        match = key(row)
        record = recorded.get(match)
        if record is None:
            record = lock_meta(row,now)
            record.update(picks=picks, at=now.isoformat(), tickets={}, model_version=(row.get("analysis")or{}).get("score_model","legacy-dc"))
            baseline=(row.get("analysis")or{}).get("legacy_score_goals",{}).get("scores")
            if record["model_version"]!="legacy-dc" and baseline:
                record["baseline_picks"]=baseline

            records.append(record)
            recorded[match] = record
        if (record["home"],record["away"]) != (row["home"],row["away"]):
            continue
        offer = offers.get(match)
        if not offer or offer.get("pool_selling") is not True or str(offer.get("match_id"))!=row.get("official_match_id") or not strict_time(offer.get("source_at")) or not timedelta(0)<=now-strict_time(offer["source_at"])<=QUOTE_MAX_AGE or (offer["home"], offer["away"]) != (row["home"], row["away"]):
            continue
        for width in (1, 3):
            picks = record["picks"][:width]
            if picks != ((row.get("analysis") or {}).get("scores") or [])[:width]:continue
            fields = [f"s{home:02d}s{away:02d}" for home, away, _ in picks]
            prices = [price(offer["crs"].get(f)) for f in fields]
            if len(picks) == width and all(prices):
                record["tickets"].setdefault(str(width), dict(prices=prices, at=offer["source_at"], **lock_meta(row,now)))


def report(history, now):
    days = (now.date() - timedelta(days=14)).isoformat()
    draws = {(*key(row), row["home"], row["away"]): row for row in history.get("draws", []) if valid_lock(row) and row.get("official_confirmation") is True}
    out = {str(n): dict(hits=0, settled=0, pending=0, simulated=0, cost=0, payout=0) for n in (1, 3)}
    seen=set()
    for row in history.get("score_locks", []):
        if not valid_lock(row) or row["official_match_id"] in seen or issue_day(row) < days:
            continue
        seen.add(row["official_match_id"])
        result = draws.get((*key(row), row["home"], row["away"]), {})
        if result and result.get("official_match_id")!=row["official_match_id"]:result={}
        if result.get("void"):
            continue
        score = result.get("score")
        if not score or not all(part.isdecimal() for part in score.split(":")) or score.count(":") != 1:
            for width in (1, 3):
                out[str(width)]["pending"] += int(len(row["picks"]) >= width)
            continue
        final = tuple(map(int, score.split(":")))
        for width in (1, 3):
            picks = row["picks"][:width]
            if len(picks) < width:
                continue
            stats = out[str(width)]
            winner = next((index for index, (home, away, _) in enumerate(picks) if (home, away) == final), None)
            stats["settled"] += 1
            stats["hits"] += int(winner is not None)
            ticket = row["tickets"].get(str(width))
            if ticket and valid_lock(ticket) and ticket.get("official_match_id")==row["official_match_id"] and len(ticket.get("prices",[]))==width and all(type(v) in (int,float) and isfinite(v) and v>1 for v in ticket["prices"]):
                stats["simulated"] += 1
                stats["cost"] += STAKE
                if winner is not None:
                    stats["payout"] += STAKE / width * ticket["prices"][winner]
    return out
