#!/usr/bin/env python3
"""Build only the active prospective search index from durable preclose locks."""
import json
from pathlib import Path
from research_epoch import epoch_docs_ok, atomic_json
from sale_fresh import valid_lock

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"
OUT=DATA/"match-search.json"


def read_json(path, default):
    try:return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,ValueError):return default


def identity(row):
    if not all(row.get(k) for k in ("official_match_id","match_no","home","away","kickoff")):return None
    return tuple(str(row[k]) for k in ("official_match_id","match_no","home","away","kickoff"))


def picks(row):
    one=row.get("single_pick") or row.get("single") or row.get("pick") or []
    one=[one] if isinstance(one,str) else list(one) if isinstance(one,(tuple,list)) else []
    two=row.get("dual") or row.get("pick") or one
    two=[two] if isinstance(two,str) else list(two) if isinstance(two,(tuple,list)) else []
    return one,two


def record_current(board,history):
    """Never resume a derived search file, archived boards, or unlocked draws."""
    index={}
    if epoch_docs_ok(board,history):
        for group in ("primary","secondary","listed","sale"):
            for r in history.get(group,[]):
                if not valid_lock(r) or not identity(r):continue
                no=identity(r);old=index.get(no)
                if old:continue
                one,two=picks(r)
                listed=group!="sale"
                fields={k:r.get(k) for k in ("research_epoch","epoch_started_at","official_match_id","sale_verified","quote_at","sale_source_at","forecast_at","forecast_version","forecast_revision","locked_at","cutoff","api_fixture_id","match_no","home","away","kickoff","confidence","single_rate","reason","why_out")}
                fields.update(id="/".join(no),date=r.get("date") or r["kickoff"][:10],listed=listed,pick=one,dual=two,result="",score="")
                index[no]=fields
        for group in ("draws","sale","listed","primary","secondary"):
            for r in history.get(group,[]):
                if r.get("official_confirmation") is not True or not r.get("result"):continue
                row=index.get(identity(r))
                if row and (not r.get("api_fixture_id") or str(r["api_fixture_id"])==str(row["api_fixture_id"])):
                    row.update(result=r["result"],score=r.get("score") or "",official_confirmation=True)
    rows=sorted(index.values(),key=lambda r:(r["date"],r["kickoff"],r["match_no"],r["id"]))
    atomic_json(OUT,rows)
    return rows


def build():
    return record_current(read_json(DATA/"board.json",{}),read_json(DATA/"history.json",{}))


if __name__=="__main__":
    rows=build()
    print(f"active search rows {len(rows)} listed {sum(bool(r['listed']) for r in rows)}")
