"""Independent goal recommendations for the full lottery slate."""
import json
import math
import subprocess
import ssl
from datetime import datetime,timezone,timedelta
from match_analysis import percentages
from pacecal_runtime import provenance

URL = "https://webapi.sporttery.cn/gateway/jc/football/getMatchCalculatorV1.qry?poolCode=ttg&channel=c"


def fixtures(doc, code="ttg"):
    if not doc.get("success"):
        raise ValueError("总进球开售列表未返回")
    for group in doc["value"]["matchInfoList"]:
        for r in group["subMatchList"]:
            if r.get("matchStatus") != "Selling" or r.get("isHide"):
                continue
            if r.get("poolList") and not any(x.get("poolCode")==code.upper() and x.get("poolStatus")=="Selling"
                                             for x in r["poolList"]):
                continue
            pool = next((x for x in r.get("poolList") or [] if x.get("poolCode") == code.upper()), {})
            yield dict(pool_selling=pool.get("poolStatus")=="Selling", pool_single=pool.get("single") == 1, pool_combo=pool.get("allUp") == 1, match_no=r["matchNumStr"],kickoff=r["matchDate"]+" "+r["matchTime"][:5],
                       home=r["homeTeamAbbName"],away=r["awayTeamAbbName"],league=r["leagueAbbName"],
                       single=any(x.get("single")==1 and x["poolCode"]=="HAD" for x in r.get("poolList") or []),
                       match_id=r.get("matchId"), **{code:r.get(code) or {}})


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
    span=max(range(7),key=lambda i:pct[i]+pct[i+1])
    display=percentages(inv)
    return dict(totals=display,span=span,span_pct=round(sum(display[span:span+2]),1),
                low=round(sum(display[:3]),1),source="market",score_total_source="market-eight-outcome",
                score_model_status="market-only")


def build(rows, official):
    # Start from every on-sale game, before any qualification or ranking decisions.
    fields=("match_no","kickoff","home","away","league","started","cutoff","sale_verified","official_match_id","quote_at","sale_source_at","forecast_at","forecast_version","forecast_revision","research_epoch","epoch_started_at")
    results={}
    for row in rows:
        if row.get("started") or row.get("void") or row.get("result"):
            continue
        item={k:row.get(k) for k in fields}
        a=row.get("analysis")
        if a and a.get("totals"):
            labelled=provenance(a)
            item["estimate"]={k:labelled.get(k) for k in ("totals","span","span_pct","low","approx","scores",
                "score_model","score_model_sample","score_model_at","score_model_status","score_total_source",
                "score_expected","direction_expected","direction_source","handicap_source")}
            # This export represents the score/total distribution, not the old direction model.
            # Keep the original direction mean in a separately named field for comparison.
            item["estimate"]["expected"]=labelled.get("score_expected")
            item["estimate"]["expected_source"]=labelled.get("score_total_source")
            item["estimate"]["source"]="model"
        results[row["kickoff"],row["match_no"]]=item
    for row in official:
        key=row["kickoff"],row["match_no"]
        item=results.setdefault(key,{k:row.get(k) for k in fields})
        if "estimate" not in item:
            item["estimate"]=market_totals(row["ttg"])
    return sorted(results.values(),key=lambda r:(r["kickoff"][:10],r["match_no"]))



def fetch_pools(request, *, use_system_certs=False, schedule_out=None):
    pools={}
    for code in ("ttg","hhad","had","crs","hafu"):
        url=URL.replace("=ttg","="+code)
        for fallback in ((False,True) if use_system_certs else (False,)):
            try:
                if fallback:
                    # Use the platform trust store if Python cannot reach the feed.
                    raw=subprocess.check_output(["curl","-q","-fsS","--max-time","8","--referer",
                        "https://www.sporttery.cn/",url],timeout=10)
                else:
                    status,_,raw=request(url,headers={"User-Agent":"Mozilla/5.0","Referer":"https://www.sporttery.cn/"},timeout=8)
                    if status!=200:
                        break
                received=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
                doc=json.loads(raw)
                if code=="had" and schedule_out is not None:
                    from schedule_horizon import schedule_rows
                    # Published-schedule display is independent of sale parsing.
                    # A malformed optional metadata field cannot suppress the old path.
                    try:schedule_out.extend(schedule_rows(doc,received,datetime.fromisoformat(received),url))
                    except (ValueError,KeyError,TypeError,AttributeError):pass
                pools[code]=[dict(r,source_at=received) for r in fixtures(doc,code)]
                break
            except (ValueError,KeyError,TypeError,AttributeError):
                break
            except (OSError,subprocess.SubprocessError) as exc:
                if not isinstance(getattr(exc,"reason",exc),ssl.SSLCertVerificationError):
                    break
    return pools


def price(value):
    try:
        n=float(value)
        return n if math.isfinite(n) and n>1 else None
    except (TypeError,ValueError):
        return None


def key(row):
    return row["kickoff"],row["match_no"]


def merge(rows,pools):
    """Include single-pool matches before matching teams and running any model."""
    by={key(r):dict(r,odds=dict(r["odds"])) for r in rows}
    for code,items in pools.items():
        for game in items:
            if key(game) not in by:
                by[key(game)]={**{k:game[k] for k in ("kickoff","match_no","home","away","league")},
                    "single":False,"cutoff":"","fixture_id":"jc-"+str(game["match_id"] or key(game)),
                    "handicap":"","odds":dict.fromkeys(("home","draw","away","handicap_home","handicap_draw","handicap_away"))}
            r=by[key(game)]
            if code in ("ttg","crs","hafu"):
                continue
            raw=game[code]
            prefix="handicap_" if code=="hhad" else ""
            if prefix:
                r["handicap"]=str(raw.get("goalLine") or "")
            else:
                r["single"]=game["single"]
            for name in ("home","draw","away"):
                r["odds"][prefix+name]=price(raw.get(name[0]))
    return list(by.values())


SCORE_OUTCOMES = [
    (home, away) for home in range(6) for away in range(6)
    if home == away <= 3 or (home != away and min(home, away) <= 2)
]
EXTRA_OUTCOMES = {
    "crs": [(f"s{home:02d}s{away:02d}", f"{home}:{away}") for home, away in SCORE_OUTCOMES]
           + [("s1sh", "胜其他"), ("s1sd", "平其他"), ("s1sa", "负其他")],
    "hafu": [(half + full, a + "/" + b) for half, a in zip("hda", "胜平负")
             for full, b in zip("hda", "胜平负")],
}


def publish(board, pools):
    rows=[r for name in ("primary","secondary","board") for r in board.get(name,[])]
    by={key(r):r for r in rows}
    open_pools = {code:{key(r):r for r in pools.get(code,[])} for code in ("had","hhad","ttg","crs","hafu")}
    totals={k:market_totals(r["ttg"]) for k,r in open_pools["ttg"].items()}
    handicaps=open_pools["hhad"]
    items=build(rows,pools.get("ttg",[]))
    for item in items:
        k=key(item)
        r=by.get(k,{})
        a=r.get("analysis") or {}
        estimate=item.get("estimate")
        market=totals.get(k)
        item["lottery_pools"] = {}
        for code, available in open_pools.items():
            fixture = available.get(k)
            if not fixture:
                continue
            if (fixture["home"],fixture["away"]) != (item["home"],item["away"]):
                continue
            if code in EXTRA_OUTCOMES:
                outcomes = EXTRA_OUTCOMES[code]
                raw = fixture[code]
                enabled = [price(raw.get(field))
                           for field, _ in outcomes]
                if any(enabled):
                    item["lottery_pools"][code] = dict(
                        prices=enabled, labels=[label for _, label in outcomes],
                        single=fixture["pool_single"], combo=fixture["pool_combo"], at=fixture.get("source_at"), official_match_id=fixture.get("match_id"))
                continue
            fields = ("h","d","a") if code != "ttg" else tuple(f"s{i}" for i in range(8))
            prices = [price(fixture[code].get(field)) for field in fields]
            if all(prices):
                item["lottery_pools"][code] = dict(prices=prices, single=fixture["pool_single"],
                    combo=fixture["pool_combo"], line=fixture[code].get("goalLine") if code=="hhad" else None, at=fixture.get("source_at"), official_match_id=fixture.get("match_id"))
        if "ttg" not in pools:
            item["goal_reason"]="进球数开售清单暂未同步"
        elif k not in totals:
            item["goal_reason"]="本场未开进球数"
            item.pop("estimate",None)
        elif not market:
            item["goal_reason"]="八档赔率待补"
        elif not estimate or estimate["source"]!="model":
            item["goal_reason"]="仅有市场估算"
        elif estimate["span_pct"]<45:
            item["goal_reason"]="区间概率低于 45%"
        elif market["span"]!=estimate["span"]:
            item["goal_reason"]="模型与市场区间不同"
        else:
            item["goal_ranked"]=True
            item["goal_reason"]="模型与市场区间一致，概率达到 45%"
        if market:
            item["market_span"]=market["span"]
        item["line_open"]=k in handicaps if "hhad" in pools else None
        prices=[(r.get("odds") or {}).get("handicap_"+x) for x in ("home","draw","away")]
        prob=a.get("handicap")
        if item["line_open"] is False:
            item["line_reason"]="本场未开让球"
        elif not prob or a.get("line") is None:
            item["line_reason"]="让球数或球队资料待补"
        else:
            first,second,_=sorted(range(3),key=lambda i:-prob[i])
            gap=round(prob[first]-prob[second],1)
            item["line_tip"]=dict(value=a["line"],prob=prob,pick=first,prices=prices,gap=gap,
                source=provenance(a).get("handicap_source"))
            offer = item["lottery_pools"].get("hhad")
            if offer and str(offer.get("line")).lstrip("+") != str(a["line"]):
                item["line_open"] = False
                item["line_reason"] = "让球盘口待核对"
            elif item["line_open"] is None and not (
                board.get("sources", {}).get("lottery", {}).get("ok")
                and not board["sources"]["lottery"].get("cached")
                and str(r.get("handicap", "")).lstrip("+") == str(a["line"])
                and all(price(x) for x in prices)
            ):
                item["line_reason"]="让球开售清单暂未同步"
            elif not all(price(x) for x in prices):
                item["line_reason"]="让球赔率待补"
            elif prob[first]<45 or gap<10:
                item["line_reason"]="首选不足 45% 或领先不足 10 个百分点"
            elif prices[first]!=min(prices):
                item["line_reason"]="模型与赔率方向不同"
            else:
                item["line_ranked"]=True
                item["line_reason"]="模型与赔率同向，首选至少 45% 且领先至少 10 个百分点"
        handicap_fallback(r, item)
    board["goal_fixtures"]=items
    board["market_sources"]={k:len(v) for k,v in pools.items()}


def handicap_fallback(row, item):
    """Keep handicap selections outside the ordinary 1X2 ledger."""
    row.pop("line_fallback", None)
    odds = row.get("odds") or {}
    tip = item.get("line_tip")
    if not tip or str(tip["value"]) != str(row.get("handicap", "")).lstrip("+"):
        return
    i = tip["pick"]
    probability = tip["prob"][i]
    quote = price(tip["prices"][i])
    if not quote:
        return
    threshold = 100 / quote
    score = min(100, round(probability + tip["gap"] / 2 + (4 if row.get("lineup_confirmed") else 0)))
    reason = item["line_reason"]
    if item.get("line_ranked") and probability <= threshold:
        reason = f"模型概率 {probability}% 未超过保本线 {threshold:.1f}%"
        item["line_ranked"] = False
    item["line_reason"] = reason
    if all(price(odds.get(side)) for side in ("home", "draw", "away")):
        return
    row["line_fallback"] = dict(pick=i, rate=probability, value=tip["value"],
                                score=score, threshold=round(threshold, 1),
                                ranked=bool(item.get("line_ranked")), reason=reason)
    row["why_out"] = "" if item.get("line_ranked") else reason
    row["move"] = "普通胜平负暂无报价 · 按让球评估"
