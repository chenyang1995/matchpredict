"""Collect once, publish only sealed direction predictions and observation data."""
import json
from pathlib import Path
import subprocess


def seal(value):
    process = subprocess.run(["node", str(Path(__file__).with_name("seal-feed.mjs"))],
                             input=json.dumps(value,ensure_ascii=False).encode(),
                             capture_output=True,check=True,timeout=20)
    return json.loads(process.stdout)


def restore(history, ledger):
    """Only IDs and times are needed to continue watching fixtures on a new runner."""
    desk = ledger.get("desk", {})
    if desk:
        history["direction"] = [dict(row, _watch=True) for row in desk["watch"]]
        history["direction_legacy"] = [dict(row, _watch=True) for row in desk.get("legacy", [])]
        history["direction_checked"] = desk.get("checked", {})


def emit(history, ledger, board, samples=None):
    desk = ledger.setdefault("desk", {"log":[]})
    events = {"observations":samples or [],"audit":history.pop("_direction_audit",{})}
    for src,dest in (("direction","watch"),("direction_legacy","legacy")):
        rows = history.pop(src, [])
        events[src] = [r for r in rows if not r.get("_watch")]
        events[dest] = [dict(api_fixture_id=r["api_fixture_id"], score=r.get("score"),
                             result=r.get("result"), void=r.get("void",False),
                             settled_at=r.get("settled_at"))
                        for r in rows if r.get("_watch") and (r.get("result") or r.get("void"))]
        desk[dest] = [dict(api_fixture_id=r["api_fixture_id"],kickoff=r["kickoff"],
                           settled=bool(r.get("settled") or r.get("void")))
                      for r in rows]
    desk["checked"] = history.pop("direction_checked", {})
    if any(events.values()):
        desk["log"].append(seal(events))
    for name in ("direction","direction_history"):
        board.pop(name,None)


def observe(rows, key, now, request):
    """Research-only samples from at most two ongoing matches per scan."""
    if not key:
        return []
    attempts = 0
    out = []
    for r in rows:
        if r.get("settled") or r.get("void"):
            continue
        from datetime import datetime
        start = datetime.fromisoformat(r["kickoff"]).replace(tzinfo=now.tzinfo)
        if not 0 < (now-start).total_seconds() < 115*60:
            continue
        if attempts >= 2:
            break
        attempts += 1
        fid = r["api_fixture_id"]
        sample = dict(id=fid, at=now.isoformat(timespec="minutes"), corners=[], markets=[])
        try:
            stats = request(f"/fixtures/statistics?fixture={fid}", key)
            for team in stats.get("response") or []:
                for stat in team.get("statistics") or []:
                    if stat.get("type") == "Corner Kicks" and stat.get("value") is not None:
                        sample["corners"].append([team["team"]["name"],stat["value"]])
            if int(stats.get("_remaining",10000)) < 250:
                break
            live = request(f"/odds/live?fixture={fid}",key)
            if int(live.get("_remaining",10000)) < 250:
                break
            for block in live.get("response") or []:
                for market in block.get("odds") or []:
                    name = market.get("name") or ""
                    if "corner" in name.lower() or name in ("Match Winner","1X2","Fulltime Result"):
                        values = [dict(value=v.get("value"),line=v.get("handicap"),price=v.get("odd"))
                                  for v in market.get("values") or [] if not v.get("suspended") and v.get("odd")]
                        if values:
                            sample["markets"].append({"name":name,"values":values[:10]})
        except (ValueError,KeyError,OSError,TypeError):
            sample["incomplete"]=True
        if sample["corners"] or sample["markets"]:
            out.append(sample)
        if len(out)>=2:
            break
    return out
