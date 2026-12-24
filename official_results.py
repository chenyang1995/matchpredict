"""Fail-closed official result verification, private explicitly authorized inputs only.
No network, no automatic confirmation of secondary-provider scores.
"""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlsplit
import json,os,re

CST=timezone(timedelta(hours=8))
ROOT=Path(__file__).resolve().parent

def when(value,allow_local=False):
    try:
        t=datetime.fromisoformat(value)
        if t.tzinfo is None:
            if not allow_local:return None
            t=t.replace(tzinfo=CST)
        return t.astimezone(CST)
    except (ValueError,TypeError):return None

def official_url(value,host):
    try:
        u=urlsplit(value)
        return u.scheme=="https" and u.hostname in (host,"www."+host) and not u.username and not u.password and u.port in (None,443)
    except (ValueError,TypeError):return False

def score(value):
    if not isinstance(value,str) or not re.fullmatch(r"\d{1,2}:\d{1,2}",value):return None
    return tuple(map(int,value.split(":")))

def direction(pair):return "主胜" if pair[0]>pair[1] else "客胜" if pair[0]<pair[1] else "平"

def normalized_jc(raw,now):
    if not isinstance(raw,dict) or raw.get("official_confirmation") is not True:return None
    fid=str(raw.get("api_fixture_id",""));issue=raw.get("issue");status=raw.get("status")
    if not fid.isdigit() or not isinstance(issue,str) or not issue.strip() or status not in ("settled","void"):return None
    if not all(isinstance(raw.get(k),str) and raw[k].strip() for k in ("match_no","home","away")):return None
    if not re.fullmatch(r"周[一二三四五六日]\d{3}",raw["match_no"]):return None
    src=raw.get("result_source")
    if not official_url(src,"sporttery.cn"):return None
    at=when(raw.get("confirmed_at"));cut=when(raw.get("cutoff"),True);kick=when(raw.get("kickoff"),True)
    if at is None or cut is None or kick is None or not cut<=kick or at<cut or at>now:return None
    pair=score(raw.get("score"));half=score(raw.get("half"))
    if status=="settled":
        if pair is None or at<kick or raw.get("result")!=direction(pair):return None
        if half and (half[0]>pair[0] or half[1]>pair[1]):return None
    elif raw.get("result") not in (None,"void") or raw.get("score") not in (None,""):return None
    return {**raw,"api_fixture_id":fid,"result":direction(pair) if status=="settled" else None,
            "score":raw.get("score") if status=="settled" else None,"half":raw.get("half") if half and status=="settled" else None,"confirmed_at":at.isoformat()}

def load_jc_results(now,path=None):
    if os.environ.get("MATCHPREDICT_OFFICIAL_JC_RESULTS_AUTHORIZED")!="true":return {}
    location=path or os.environ.get("MATCHPREDICT_OFFICIAL_JC_RESULTS_FILE")
    if not location:return {}
    p=Path(location).expanduser().resolve()
    if p==ROOT or ROOT in p.parents:return {}
    try:
        doc=json.loads(p.read_text(encoding="utf8"))
        rows=doc.get("results") if isinstance(doc,dict) else doc
        if not isinstance(rows,list):return {}
    except (OSError,ValueError):return {}
    found={};conflicts=set()
    for raw in rows:
        r=normalized_jc(raw,now)
        if r is None:continue
        fid=r["api_fixture_id"]
        if fid in found and found[fid]!=r:conflicts.add(fid)
        else:found[fid]=r
    return {k:v for k,v in found.items() if k not in conflicts}

def confirmed_jc(row,records,now):
    fid=str(row.get("api_fixture_id",""))
    raw=records.get(fid)
    r=normalized_jc(raw,now)
    if r is None:return None
    if row.get("match_no")!=r["match_no"]:return None
    if row.get("home")!=r["home"] or row.get("away")!=r["away"]:return None
    if when(row.get("kickoff"),True)!=when(r["kickoff"],True):return None
    if row.get("cutoff") and when(row.get("cutoff"),True)!=when(r["cutoff"],True):return None
    if row.get("official_issue") not in (None,"",r["issue"]) or row.get("issue") not in (None,"",r["issue"]):return None
    return r

def provenance(r):
    return {"official_confirmation":True,"result_source":r["result_source"],"official_issue":r["issue"],"confirmed_at":r["confirmed_at"],"settled_at":r["confirmed_at"]}

EPOCH="V150-2026-12-24"
EPOCH_START="2026-12-24T14:56:00+08:00"

def active_epoch(doc):
    return doc.get("research_epoch")==EPOCH and doc.get("epoch_started_at")==EPOCH_START

def north_market_result(row,market,fixture_id,issue,cutoff,locked_at,now):
    m=(row.get("markets") or {}).get(market,{})
    if row.get("id")!=fixture_id or row.get("issue")!=issue:return None
    if m.get("official_confirmation") is not True or m.get("fixture_id")!=fixture_id or m.get("issue")!=issue or m.get("market")!=market:return None
    if not official_url(m.get("source"),"bjlot.com.cn"):return None
    game={"handicap":200,"goals":230,"score":250,"odd_even":210,"half_full":240}.get(market)
    if game is None or urlsplit(m["source"]).path!=f"/data/{game}ParlayGetGame_{issue}.xml":return None
    at=when(m.get("confirmed_at"));c=when(cutoff,True);l=when(locked_at)
    if not all((at,c,l)) or not when(EPOCH_START)<=l<c<=at<=now:return None
    if row.get("cutoff") and when(row["cutoff"],True)!=c:return None
    if m.get("status")=="void" and not m.get("winning") and not m.get("draw_sp"):return m
    if m.get("status")!="settled" or not m.get("winning"):return None
    from decimal import Decimal, InvalidOperation
    try:
        price=Decimal(str(m.get("draw_sp")))
        if not price.is_finite() or price<=0:return None
    except (InvalidOperation,ValueError):return None
    return m
