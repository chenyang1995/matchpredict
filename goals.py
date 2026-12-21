"""Independent goal recommendations for the full lottery slate."""
import json
import math
from match_analysis import percentages

URL = "https://webapi.sporttery.cn/gateway/jc/football/getMatchCalculatorV1.qry?poolCode=ttg&channel=c"


def fixtures(doc):
    if not doc.get("success"):
        raise ValueError("总进球开售列表未返回")
    for group in doc["value"]["matchInfoList"]:
        for r in group["subMatchList"]:
            if r.get("matchStatus") != "Selling" or r.get("isHide"):
                continue
            if r.get("poolList") and not any(x.get("poolCode")=="TTG" and x.get("poolStatus")=="Selling"
                                             for x in r["poolList"]):
                continue
            yield dict(match_no=r["matchNumStr"],kickoff=r["matchDate"]+" "+r["matchTime"][:5],
                       home=r["homeTeamAbbName"],away=r["awayTeamAbbName"],league=r["leagueAbbName"],
                       ttg=r.get("ttg") or {})


def market_totals(ttg):
    """Use all eight direct prices, normalized for margin. No 1X2 assumptions."""
    try:
        odds=[float(ttg[f"s{i}"]) for i in range(8)]
    except (KeyError,TypeError,ValueError):
        return None
    if not all(math.isfinite(x) and x>1 for x in odds):
        return None
    inv=[1/x for x in odds]
    pct=[100*v/sum(inv) for v in inv]
    span=max(range(6),key=lambda i:pct[i]+pct[i+1])
    return dict(totals=percentages(inv),span=span,span_pct=round(sum(pct[span:span+2]),1),
                low=round(sum(pct[:3]),1),source="market")


def build(rows, official):
    # Start from every on-sale game, before any qualification or ranking decisions.
    fields=("match_no","kickoff","home","away","league","started")
    results={}
    for row in rows:
        if row.get("started") or row.get("void") or row.get("result"):
            continue
        item={k:row.get(k) for k in fields}
        a=row.get("analysis")
        if a and a.get("totals"):
            item["estimate"]={k:a.get(k) for k in ("totals","span","span_pct","low","expected","approx")}
            item["estimate"]["source"]="model"
        results[row["kickoff"],row["match_no"]]=item
    for row in official:
        key=row["kickoff"],row["match_no"]
        item=results.setdefault(key,{k:row.get(k) for k in fields})
        if "estimate" not in item:
            item["estimate"]=market_totals(row["ttg"])
    return sorted(results.values(),key=lambda r:(r["kickoff"][:10],r["match_no"]))


def publish(board, request):
    rows=[r for name in ("primary","secondary","board") for r in board.get(name,[])]
    try:
        status,_,raw=request(URL,headers={"User-Agent":"Mozilla/5.0","Referer":"https://www.sporttery.cn/"},timeout=8)
        official=list(fixtures(json.loads(raw))) if status==200 else []
    except (ValueError,KeyError,TypeError,OSError,AttributeError):
        official=[]
    board["goal_fixtures"]=build(rows,official)
