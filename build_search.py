#!/usr/bin/env python3
"""Build the match search index from saved boards, history, and the current board."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = DATA / "match-search.json"


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def row_key(day, item):
    return f"{day}-{item.get('match_no') or ''}-{item.get('home') or ''}"


def listed_pick(item):
    single = item.get("single_pick") or item.get("pick") or []
    if isinstance(single, str):
        single = [single]
    dual = item.get("pick") or item.get("dual") or single
    if item.get("dual"):
        dual = item.get("dual")
    return list(single), list(dual)


def remember(index, day, item, listed):
    if not day or not item.get("match_no") or not item.get("home"):
        return
    key = row_key(day, item)
    single, dual = listed_pick(item)
    current = index.get(key) or {
        "id": key,
        "date": day,
        "match_no": item.get("match_no"),
        "home": item.get("home"),
        "away": item.get("away"),
        "kickoff": item.get("kickoff") or "",
        "listed": False,
        "pick": [],
        "dual": [],
        "single_rate": 0,
        "confidence": None,
        "reason": "",
        "why_out": "",
        "api_fixture_id": item.get("api_fixture_id"),
        "result": "",
        "score": "",
    }
    current["away"] = item.get("away") or current["away"]
    current["kickoff"] = item.get("kickoff") or current["kickoff"]
    current["api_fixture_id"] = item.get("api_fixture_id") or current.get("api_fixture_id")
    if not current["listed"] and item.get("confidence") is not None:
        current["confidence"] = item.get("confidence")
    if listed and not current["listed"]:
        current["listed"] = True
        current["pick"] = single
        current["dual"] = dual
        current["single_rate"] = item.get("single_rate") or 0
        current["reason"] = item.get("reason") or item.get("context") or current.get("reason") or ""
        current["why_out"] = ""
    elif not current["listed"]:
        current["pick"] = single
        current["dual"] = dual
        current["single_rate"] = item.get("single_rate") or current.get("single_rate") or 0
        current["reason"] = item.get("reason") or current.get("reason") or ""
        current["why_out"] = item.get("why_out") or current.get("why_out") or ""
    if item.get("result"):
        current["result"] = item.get("result")
        current["score"] = item.get("score") or current.get("score") or ""
    index[key] = current


def absorb_board(index, board, day=None):
    day = day or str(board.get("beijing_now") or "")[:10]
    now = str(board.get("beijing_now") or "")
    listed_ids = set()
    for section in ("primary", "secondary"):
        for item in board.get(section) or []:
            kick = item.get("kickoff") or ""
            if kick and now and now >= kick:
                continue
            listed_ids.add(item.get("match_no"))
            remember(index, day, item, True)
    for item in board.get("board") or []:
        kick = item.get("kickoff") or ""
        if kick and now and now >= kick:
            continue
        remember(index, day, item, item.get("match_no") in listed_ids)
    for item in ((board.get("history") or {}).get("recent") or []):
        if not item.get("result"):
            continue
        for row in index.values():
            same = (item.get("api_fixture_id") and row.get("api_fixture_id") == item.get("api_fixture_id")) or (
                row.get("match_no") == item.get("match_no") and row.get("home") == item.get("home") and row.get("kickoff") == item.get("kickoff")
            )
            if same:
                row["result"] = item.get("result")
                row["score"] = item.get("score") or row.get("score") or ""


def absorb_history(index, history):
    rows = list(history.get("draws") or []) + list(history.get("listed") or []) + list(history.get("primary") or []) + list(history.get("secondary") or [])
    for item in rows:
        if not item.get("result"):
            continue
        for row in index.values():
            same = (item.get("api_fixture_id") and row.get("api_fixture_id") == item.get("api_fixture_id")) or (
                row.get("match_no") == item.get("match_no") and row.get("home") == item.get("home") and row.get("kickoff") == item.get("kickoff")
            )
            if same and not row.get("result"):
                row["result"] = item.get("result")
                row["score"] = item.get("score") or ""


def build(snapshot_dir=None):
    index = {}
    folder = Path(snapshot_dir) if snapshot_dir else Path("/tmp/matchpredict-boards")
    boards = []
    if folder.exists():
        for path in folder.glob("*.json"):
            board = read_json(path, None)
            if isinstance(board, dict):
                boards.append(board)
    boards.sort(key=lambda item: str(item.get("beijing_now") or ""))
    for board in boards:
        absorb_board(index, board)
    current = read_json(DATA / "board.json", {})
    if current:
        absorb_board(index, current)
    absorb_history(index, read_json(DATA / "history.json", {}))
    rows = sorted(index.values(), key=lambda item: (item.get("date") or "", item.get("kickoff") or "", item.get("match_no") or ""))
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rows


def record_current(board, history):
    previous = history.get("search") or read_json(OUT, [])
    index = {row.get("id"): row for row in previous if isinstance(row, dict) and row.get("id")}
    absorb_board(index, board or {})
    absorb_history(index, history or {})
    rows = sorted(index.values(), key=lambda item: (item.get("date") or "", item.get("kickoff") or "", item.get("match_no") or ""))
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rows


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else None
    rows = build(folder)
    listed = sum(1 for row in rows if row.get("listed"))
    print(f"search rows {len(rows)} listed {listed}")
