"""Lock exact-score predictions and settle independent virtual singles."""
from datetime import timedelta

from goals import key, price
from mixed_replay import STAKE, issue_day


def lock(history, board, pools, now):
    records = history.setdefault("score_locks", [])
    recorded = {key(row): row for row in records}
    offers = {key(row): row for row in pools.get("crs", []) if row["pool_single"]}
    stamp = now.strftime("%Y-%m-%d %H:%M")
    for row in [*board.get("primary", []), *board.get("secondary", []), *board.get("board", [])]:
        picks = (row.get("analysis") or {}).get("scores")
        if not picks or row.get("started") or row.get("void") or row.get("result") or row["kickoff"] <= stamp:
            continue
        match = key(row)
        record = recorded.get(match)
        if record is None:
            record = {field: row[field] for field in ("kickoff", "match_no", "home", "away")}
            record.update(picks=picks, at=now.isoformat(), tickets={}, model_version=(row.get("analysis")or{}).get("score_model","legacy-dc"))
            baseline=(row.get("analysis")or{}).get("legacy_score_goals",{}).get("scores")
            if record["model_version"]!="legacy-dc" and baseline:
                record["baseline_picks"]=baseline

            records.append(record)
            recorded[match] = record
        if (record["home"],record["away"]) != (row["home"],row["away"]):
            continue
        offer = offers.get(match)
        if not offer or (offer["home"], offer["away"]) != (row["home"], row["away"]):
            continue
        for width in (1, 3):
            picks = record["picks"][:width]
            fields = [f"s{home:02d}s{away:02d}" for home, away, _ in picks]
            prices = [price(offer["crs"].get(f)) for f in fields]
            if len(picks) == width and all(prices):
                record["tickets"].setdefault(str(width), dict(prices=prices, at=now.isoformat()))


def report(history, now):
    days = (now.date() - timedelta(days=14)).isoformat()
    draws = {(*key(row), row["home"], row["away"]): row for row in history.get("draws", [])}
    out = {str(n): dict(hits=0, settled=0, pending=0, simulated=0, cost=0, payout=0) for n in (1, 3)}
    for row in history.get("score_locks", []):
        if issue_day(row) < days:
            continue
        result = draws.get((*key(row), row["home"], row["away"]), {})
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
            if ticket:
                stats["simulated"] += 1
                stats["cost"] += STAKE
                if winner is not None:
                    stats["payout"] += STAKE / width * ticket["prices"][winner]
    return out
