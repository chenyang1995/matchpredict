#!/usr/bin/env python3
"""Build MatchPredict board.json.

Lottery sale list: 足彩网, refreshed about once an hour so 体彩 odds can move.
Dynamic data: API-Football Pro (API_FOOTBALL_KEY) and Open-Meteo.
The key is read from the environment and is never written into JSON or the page.
"""
from __future__ import annotations

import json
from collections import Counter
import comparison
import api_predictions
import result_repair
import validation
from statistics import mean
import match_analysis
import score_replay
import mixed_replay
import paper_combo
import research_refresh
import pacecal_runtime
import score_model_stats
import goals
from research_epoch import EPOCH, EPOCH_AT, META, START, require_epoch, epoch_docs_ok, atomic_json
from sale_fresh import fresh_sale, forecast_ready, strict_time, lock_meta, valid_lock, verified_open_rows, reachable_open_rows, merge_open_rows
import math
import os
import re
import ssl
import subprocess
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
CST = timezone(timedelta(hours=8))
API = "https://v3.football.api-sports.io"
LOTTERY_URL = "https://cp.zgzcw.com/lottery/jchtplayvsForJsp.action?lotteryId=47&type=jcmini"
LOTTERY_TTL = 50 * 60
STAKE = 50.0
RHO = -0.08

# 足彩网常用简称 -> API-Football 英文队名片段（小写、无重音）
ALIASES = {
    "曼城": ["manchester city"], "曼联": ["manchester united"], "阿森纳": ["arsenal"],
    "利物浦": ["liverpool"], "切尔西": ["chelsea"], "热刺": ["tottenham"],
    "纽卡斯尔": ["newcastle"], "阿斯顿维拉": ["aston villa"], "维拉": ["aston villa"],
    "布莱顿": ["brighton"], "西汉姆": ["west ham"], "伯明翰": ["birmingham"], "西汉姆联": ["west ham"], "埃弗顿": ["everton"],
    "狼队": ["wolves", "wolverhampton"], "伯恩茅斯": ["bournemouth"], "富勒姆": ["fulham"],
    "水晶宫": ["crystal palace"], "布伦特福德": ["brentford"], "诺丁汉": ["nottingham forest"],
    "森林": ["nottingham forest"], "莱斯特": ["leicester"], "利兹": ["leeds"],
    "南安普顿": ["southampton"], "南安普敦": ["southampton"], "伊普斯维奇": ["ipswich"], "伯恩利": ["burnley"],
    "谢菲联": ["sheffield united", "sheffield utd"], "谢周三": ["sheffield wednesday"],
    "西布罗姆": ["west brom"], "桑德兰": ["sunderland"], "米德尔斯堡": ["middlesbrough"], "米堡": ["middlesbrough", "middlesbrough fc", "fc middlesbrough"],
    "诺维奇": ["norwich"], "考文垂": ["coventry"], "赫尔城": ["hull city"],
    "斯托克": ["stoke"], "沃特福德": ["watford"], "斯旺西": ["swansea"],
    "皇马": ["real madrid"], "皇家马德里": ["real madrid"], "巴萨": ["barcelona"],
    "巴塞罗那": ["barcelona"], "马竞": ["atletico madrid"], "马德里竞技": ["atletico madrid"],
    "塞维利亚": ["sevilla"], "皇家社会": ["real sociedad"], "毕尔巴鄂": ["athletic club"],
    "比利亚雷亚尔": ["villarreal"], "贝蒂斯": ["real betis"], "巴列卡诺": ["rayo vallecano"],
    "赫罗纳": ["girona"], "奥萨苏纳": ["osasuna"], "马洛卡": ["mallorca"],
    "赫塔费": ["getafe"], "塞尔塔": ["celta"], "巴伦西亚": ["valencia"],
    "阿拉维斯": ["alaves"], "拉斯帕尔马斯": ["las palmas"], "莱加内斯": ["leganes"],
    "拜仁": ["bayern"], "多特": ["borussia dortmund"], "多特蒙德": ["borussia dortmund"],
    "勒沃库森": ["bayer leverkusen"], "莱比锡": ["rb leipzig"], "莱红牛": ["rb leipzig"],
    "法兰克福": ["eintracht frankfurt"], "门兴": ["borussia monchengladbach"],
    "沃尔夫斯堡": ["wolfsburg"], "弗赖堡": ["freiburg"], "霍芬海姆": ["hoffenheim"],
    "美因茨": ["mainz"], "奥格斯堡": ["augsburg"], "不来梅": ["werder bremen"],
    "云达不来梅": ["werder bremen"], "斯图加特": ["stuttgart"], "柏林联合": ["union berlin"],
    "海登海姆": ["heidenheim"], "基尔": ["holstein kiel"], "波鸿": ["bochum"],
    "汉堡": ["hamburger", "hamburg"], "科隆": ["koln", "cologne"],
    "纽伦堡": ["nurnberg", "nuremberg"], "奥斯纳布": ["osnabruck"],
    "沙尔克": ["schalke"], "赫塔": ["hertha"], "杜塞": ["fortuna dusseldorf"],
    "国米": ["inter"], "国际米兰": ["inter"], "米兰": ["ac milan"], "AC米兰": ["ac milan"],
    "尤文": ["juventus"], "尤文图斯": ["juventus"], "那不勒斯": ["napoli"],
    "罗马": ["as roma", "roma"], "拉齐奥": ["lazio"], "亚特兰大": ["atalanta"],
    "佛罗伦萨": ["fiorentina"], "博洛尼亚": ["bologna"], "都灵": ["torino"],
    "乌迪内斯": ["udinese"], "热那亚": ["genoa"], "卡利亚里": ["cagliari"],
    "维罗纳": ["hellas verona", "verona"], "莱切": ["lecce"], "恩波利": ["empoli"],
    "蒙扎": ["monza"], "科莫": ["como"], "帕尔马": ["parma"], "威尼斯": ["venezia"],
    "弗洛西诺": ["frosinone"], "萨索洛": ["sassuolo"], "克雷莫纳": ["cremonese"],
    "巴黎": ["paris saint germain", "psg"], "巴黎圣日耳曼": ["paris saint germain"],
    "马赛": ["marseille"], "摩纳哥": ["monaco"], "里昂": ["lyon"], "里尔": ["lille"],
    "尼斯": ["nice"], "朗斯": ["lens"], "雷恩": ["rennes"], "斯特拉斯堡": ["strasbourg"],
    "图卢兹": ["toulouse"], "南特": ["nantes"], "布雷斯特": ["brest"],
    "蒙彼利埃": ["montpellier"], "兰斯": ["reims"], "勒阿弗尔": ["le havre"],
    "阿贾克斯": ["ajax"], "埃因霍温": ["psv"], "费耶诺德": ["feyenoord"],
    "阿尔克马": ["az alkmaar"], "特温特": ["twente"], "乌得勒支": ["utrecht"],
    "赫拉克勒": ["heracles"], "格拉夫": ["de graafschap"], "福图纳": ["fortuna sittard"],
    "布拉加": ["braga"], "维塞乌": ["viseu"],
    "里斯本": ["sporting cp", "sporting lisbon", "sporting clube de portugal"], "埃斯托里": ["estoril"],
    "本菲卡": ["benfica"], "波尔图": ["porto"], "葡萄牙体育": ["sporting cp"],
    "凯尔特人": ["celtic"], "流浪者": ["rangers"],
    "悉尼FC": ["sydney fc"], "珀斯光荣": ["perth glory"], "墨尔本胜利": ["melbourne victory"],
    "墨尔本城": ["melbourne city"], "西悉尼": ["western sydney"], "西悉尼流浪者": ["western sydney"],
    "纽卡斯尔喷气机": ["newcastle jets"], "伊维奇": ["ipswich"], "奥克兰FC": ["auckland"],
    "圣克拉拉": ["santa clara"], "圣塔克拉拉": ["santa clara"], "阿马多拉": ["estrela", "amadora"],
    "阿马多拉之星": ["estrela", "amadora"], "阿德莱德联": ["adelaide united"],
    "托特纳姆热刺": ["tottenham"], "AFC伯恩茅斯": ["bournemouth"], "曼彻斯特联": ["manchester united"],
    "曼彻斯特城": ["manchester city"], "诺丁汉森林": ["nottingham forest"], "西布朗维奇": ["west brom"],
    "谢菲尔德联": ["sheffield united", "sheffield utd"], "谢菲尔德星期三": ["sheffield wednesday", "sheffield wed"],
    "温哥华": ["vancouver whitecaps"], "新英格兰": ["new england"],
    "洛杉矶FC": ["los angeles fc"], "洛杉矶银河": ["la galaxy"],
    "迈阿密国际": ["inter miami"], "纽约城": ["new york city"],
    "西雅图": ["seattle sounders"], "亚特兰大联": ["atlanta united"],
    "浦和": ["urawa"], "浦和红钻": ["urawa"], "川崎": ["kawasaki"], "川崎前锋": ["kawasaki frontale"],
    "横滨水手": ["yokohama f marinos"], "神户胜利": ["vissel kobe"], "神户胜利船": ["vissel kobe"],
    "柏太阳神": ["kashiwa reysol"], "水户蜀葵": ["mito hollyhock"], "FC东京": ["fc tokyo"],
    "长崎航海": ["v-varen nagasaki", "nagasaki"], "鹿岛": ["kashima"],
    "首尔FC": ["fc seoul"], "全北": ["jeonbuk"], "蔚山": ["ulsan"],
    "布伦特": ["brentford"], "利兹联": ["leeds"], "比利亚雷": ["villarreal"],
    "桑德竞技": ["racing santander", "santander"], "埃弗斯堡": ["elversberg"],
    "墨胜利": ["melbourne victory"], "阿德莱德": ["adelaide united"], "纽喷气机": ["newcastle jets"],
    "SBV精英": ["excelsior"], "奈梅亨": ["nec nijmegen", "nijmegen"], "海牙": ["den haag"],
    "马拉加": ["malaga"], "南锡": ["nancy"],
    "利雅得胜利": ["al nassr"], "利雅得新月": ["al hilal"], "吉达联合": ["al ahli"],
    "开罗国民": ["al ahly"], "萨尔茨堡": ["salzburg"], "布鲁日": ["club brugge"],
    "加拉塔萨雷": ["galatasaray"], "费内巴切": ["fenerbahce"], "贝西克塔斯": ["besiktas"],
    "奥林匹亚科斯": ["olympiacos"], "本菲卡B": ["benfica b"],
    "里奥阿维": ["rio ave"], "法马利康": ["famalicao"],
    "麦克阿瑟": ["macarthur"], "中央海岸": ["central coast mariners", "central coast"],
    "博尔顿": ["bolton"], "沙勒罗瓦": ["charleroi"], "布莱克本": ["blackburn"],
    "卡迪夫城": ["cardiff"], "米尔沃尔": ["millwall"], "查尔顿": ["charlton"],
    "林肯城": ["lincoln"], "朴茨茅斯": ["portsmouth"], "普雷斯顿": ["preston"],
    "德比郡": ["derby"], "女王公园巡游者": ["queens park rangers", "qpr"],
    "布里斯托尔城": ["bristol city"], "斯托克城": ["stoke"], "雷克瑟姆": ["wrexham"],
    "布拉德福德城": ["bradford"], "斯托克波特郡": ["stockport"], "伯顿": ["burton"],
    "唐卡斯特": ["doncaster"], "维冈竞技": ["wigan"], "哈德斯菲尔德": ["huddersfield"],
    "布莱克浦": ["blackpool"], "莱斯特城": ["leicester"], "AFC温布尔登": ["wimbledon", "afc wimbledon"],
    "卢顿": ["luton"], "布罗姆利": ["bromley"], "曼斯菲尔德": ["mansfield"], "巴恩斯利": ["barnsley"],
    "米尔顿凯恩斯": ["milton keynes", "mk dons"], "莱顿东方": ["leyton orient"],
    "诺茨郡": ["notts county"], "剑桥联": ["cambridge"], "牛津联": ["oxford"],
    "普利茅斯": ["plymouth"], "彼得堡联": ["peterborough"], "威科姆流浪者": ["wycombe"],
    "斯蒂夫尼奇": ["stevenage"], "雷丁": ["reading"], "巴尼特": ["barnet"],
    "科尔切斯特联": ["colchester"], "布里斯托尔流浪者": ["bristol rovers"], "沃尔索尔": ["walsall"],
    "切尔滕汉姆": ["cheltenham"], "维尔港": ["port vale"], "切斯特菲尔德": ["chesterfield"],
    "北安普顿": ["northampton"], "克劳利": ["crawley"], "吉林汉姆": ["gillingham"],
    "埃克塞特城": ["exeter"], "纽波特郡": ["newport"], "弗利特伍德": ["fleetwood"],
    "克鲁": ["crewe"], "奥德汉姆": ["oldham"], "约克城": ["york"],
    "罗瑟汉姆联": ["rotherham"], "罗奇代尔": ["rochdale"], "索尔福德城": ["salford"],
    "格里姆斯比": ["grimsby"], "什鲁斯伯里": ["shrewsbury"], "斯文登": ["swindon"],
    "特兰米尔流浪者": ["tranmere"], "阿克灵顿": ["accrington"],
    "马瑟韦尔": ["motherwell"], "邓迪FC": ["dundee"], "圣米伦": ["st mirren"],
    "福尔柯克": ["falkirk"], "邓迪联": ["dundee united"], "圣约翰斯通": ["st johnstone"],
    "阿伯丁": ["aberdeen"], "科特赖克": ["kortrijk"], "色格拉布鲁日": ["cercle brugge"],
    "邓弗姆林竞技": ["dunfermline"], "拉茨流浪者": ["raith"], "利文斯顿": ["livingston"],
    "斯坦豪斯摩尔": ["stenhousemuir"], "帕尔蒂克蓟花": ["partick"], "女王公园": ["queens park"],
    "阿韦利诺": ["avellino"], "尤维斯塔比亚": ["juve stabia", "stabia"],
    "奥德赫维里鲁汶": ["oh leuven", "oud-heverlee"], "韦斯特洛": ["westerlo"],
    "基尔马诺克": ["kilmarnock"], "格拉斯哥流浪者": ["rangers"],
    "标准列日": ["standard liege", "standard"], "圣吉罗斯联合": ["union saint", "union st"],
    "沙维什": ["chaves"], "托里什恩斯": ["torreense"], "摩德纳": ["modena"], "巴勒莫": ["palermo"],
    "哈茨": ["hearts", "heart of midlothian"], "希伯尼安": ["hibernian"],
    "安德莱赫特": ["anderlecht"], "圣特赖登": ["sint truiden", "st truiden"],
    "阿雷佐": ["arezzo"], "维琴察": ["vicenza"], "卡坦扎罗": ["catanzaro"],
    "阿斯科利": ["ascoli"], "曼托瓦": ["mantova"], "帕多瓦": ["padova"],
    "南蒂罗尔": ["sudtirol", "sud tirol"], "卡拉拉": ["carrarese"],
    "恩特拉": ["entella"], "贝内文托": ["benevento"], "亨克": ["genk"], "洛默尔": ["lommel"],
    "切塞纳": ["cesena"], "比萨": ["pisa"], "根特": ["gent"], "安特卫普": ["antwerp"],
    "费尔盖拉斯": ["felgueiras"], "科英布拉大学": ["academica"],
    "桑普多利亚": ["sampdoria"], "SC法伦斯": ["farense"], "波尔蒂芒斯": ["portimonense"],
    "马里迪莫": ["maritimo"], "吉尔维森特": ["gil vicente"], "吉维森特": ["gil vicente", "gil vicente fc"], "阿罗卡": ["arouca"],
    "葡萄牙国民": ["nacional"], "葡国民": ["nacional", "cd nacional", "nacional madeira"], "纽卡斯尔联": ["newcastle"], "中央海岸水手": ["central coast"],
    "帕尔蒂克蓟花": ["partick thistle", "partick"], "女王公园": ["queens park"],
    "福尔柯克": ["falkirk"], "邓迪联": ["dundee united", "dundee utd"],
    "A F S": ["afs"], "波尔图B队": ["porto b", "fc porto b"],
}


def now_cst():
    return datetime.now(CST)


def iso(dt):
    return dt.astimezone(CST).isoformat(timespec="seconds")


def load(name, default):
    path = DATA / name
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def save(name, obj):
    DATA.mkdir(exist_ok=True)
    atomic_json(DATA / name, obj)


def http_get(url, headers=None, timeout=25):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "MatchPredict/1.0"})
    ctx = None
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as res:
            body = res.read()
            return res.status, dict(res.headers), body
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read()


def norm_en(value):
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().replace("&", " ")
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", text)
    return " ".join(text.split())


def parse_lottery(html):
    rows = []
    for match in re.finditer(r"<tr\b([^>]*)>(.*?)</tr>", html, flags=re.S | re.I):
        attrs, body = match.group(1), match.group(2)
        number = re.search(r'\bmN="([^"]+)"', attrs)
        if not number:
            continue
        klass = re.search(r'\bclass="([^"]*)"', attrs)
        klass = klass.group(1) if klass else ""
        if "beginBet" not in klass:
            continue

        def attr(name):
            found = re.search(rf'\b{name}="([^"]*)"', attrs)
            return found.group(1) if found else ""

        def title_in(cls):
            block = re.search(rf'class="{cls}[^"]*"[^>]*>(.*?)</td>', body, flags=re.S)
            if not block:
                return ""
            named = re.search(r'<a[^>]*soccer/team[^>]*title="([^"]+)"', block.group(1))
            if not named:
                named = re.search(r'<a[^>]*title="([^"]+)"', block.group(1))
            return named.group(1).strip() if named else ""

        kick = re.search(r"比赛时间:([^\"<]+)", body)
        prices = re.search(r'class="spArr"\s+value="([^"]+)"', body)
        home_odds = draw_odds = away_odds = ""
        hcap_home = hcap_draw = hcap_away = ""
        if prices:
            parts = prices.group(1).split("|")
            one = parts[0].split()
            two = parts[1].split() if len(parts) > 1 else []
            if len(one) >= 3:
                home_odds, draw_odds, away_odds = one[:3]
            if len(two) >= 3:
                hcap_home, hcap_draw, hcap_away = two[:3]
        single = attr("dg") == "1" or 'isdg="1"' in body
        rows.append({
            "match_no": number.group(1),
            "league": attr("m"),
            "home": title_in("wh-4"),
            "away": title_in("wh-6"),
            "handicap": attr("rq"),
            "cutoff": attr("t"),
            "kickoff": (kick.group(1).strip() if kick else ""),
            "single": single,
            "odds": {
                "home": num(home_odds), "draw": num(draw_odds), "away": num(away_odds),
                "handicap_home": num(hcap_home), "handicap_draw": num(hcap_draw),
                "handicap_away": num(hcap_away),
            },
            "fixture_id": re.search(r'id="tr_(\d+)"', attrs).group(1) if re.search(r'id="tr_(\d+)"', attrs) else "",
        })
    return rows


def num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 1 else None


def fetch_lottery(force=False):
    cache = load("lottery_cache.json", {})
    fetched = cache.get("fetched_at")
    fresh = False
    if fetched and not force:
        try:
            then = strict_time(fetched)
            fresh = bool(then and 0 <= (now_cst() - then).total_seconds() < LOTTERY_TTL and cache.get("matches"))
        except ValueError:
            fresh = False
    if fresh:
        return cache["matches"], {"ok": True, "message": f"使用 {fetched} 缓存的开售名单", "count": len(cache["matches"]), "cached": True, "fetched_at": fetched}
    status, _headers, body = http_get(LOTTERY_URL, headers={
        "User-Agent": "Mozilla/5.0",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": "https://cp.zgzcw.com/",
    })
    if status != 200:
        if cache.get("matches"):
            return cache["matches"], {"ok": False, "message": f"体彩页 HTTP {status}，沿用上一轮名单", "count": len(cache["matches"]), "cached": True, "fetched_at": fetched}
        return [], {"ok": False, "message": f"体彩页 HTTP {status}", "count": 0, "cached": False}
    text = body.decode("utf-8", "replace")
    if any(flag in text[:4000] for flag in ("验证码", "访问过于频繁", "安全验证")):
        if cache.get("matches"):
            return cache["matches"], {"ok": False, "message": "体彩页出现验证，沿用上一轮名单", "count": len(cache["matches"]), "cached": True, "fetched_at": fetched}
        return [], {"ok": False, "message": "体彩页出现验证，已停止", "count": 0, "cached": False}
    matches = parse_lottery(text)
    fetched_at=iso(now_cst())
    save("lottery_cache.json", {"fetched_at": fetched_at, "matches": matches})
    return matches, {"ok": True, "message": f"读取开售名单 {len(matches)} 场", "count": len(matches), "cached": False, "fetched_at":fetched_at}


# One runner, one subscription. Keep a separate reserve for final scores.
_api = {}
def reset_budget():
    _api.update(cache={}, spent=0, results=0, remaining=None, limited=False, provider_limited=False, daily_reserve=350, minute_remaining=None, last_request=None, future_full_scans=0, future_active_scans=0, refusals=0, limit_reason=None)


reset_budget()


def configure_model_budget(rows, now):
    """Use actual direct API-Sports daily remaining, not a fixed per-run cap.

    The provider's direct dashboard quota resets at 00:00 UTC. Preserve a
    modest opportunity reserve for future scheduled full scans, both
    settlement windows, North (existing daily limit 300), and a safety margin.
    Reserve planning never emits a request. Unknown future fixtures may open,
    so preserve a smaller floor for otherwise inactive scheduled windows.
    """
    left=_api.get("remaining")
    if not isinstance(left,int) or left<0:return
    utc=now.astimezone(timezone.utc)
    midnight=(utc+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    slot=utc.replace(minute=15 if utc.minute<15 else 45,second=0,microsecond=0)
    if slot<=utc:slot+=timedelta(minutes=30)
    slots=[]
    while slot<midnight:
        slots.append(slot);slot+=timedelta(minutes=30)
    cuts=[strict_time(r.get("cutoff")) for r in rows]
    active=sum(any(c and c>t for c in cuts) for t in slots)
    fixed=350+300+20*len(slots)
    available=max(0,left-fixed)
    # If scarce, distribute the remaining opportunity fairly rather than
    # reserving more than can fit. This is not an artificial scan call cap.
    wanted=60*active+20*(len(slots)-active)
    future=min(wanted,available*len(slots)//(len(slots)+1))
    _api.update(daily_reserve=fixed+future,future_full_scans=len(slots),future_active_scans=active)


def api_get(path, key, *, settlement=False):
    if path in _api["cache"]:
        return _api["cache"][path]
    category = "results" if settlement else "spent"
    left = _api["remaining"]
    reserve=0 if settlement else _api.get("daily_reserve",350)
    # No fixed ordinary per-run request ceiling. If the provider does not
    # report a usable daily quota, allow the first existing lookup only.
    reason=("provider_throttled" if _api.get("provider_limited") else
            "settlement_reserve_limit" if settlement and _api[category]>=10 else
            "daily_header_unknown" if left is None and _api["spent"]+_api["results"]>0 else
            "daily_quota_exhausted" if left is not None and left<=0 else
            "daily_reserve_protected" if left is not None and left<=reserve else
            "minute_quota_protected" if _api.get("minute_remaining") is not None and _api["minute_remaining"]<=1 else None)
    if reason:
        _api["limited"]=True
        _api["limit_reason"]=reason
        _api["refusals"]=_api.get("refusals",0)+1
        refusal={"_status":429,"_local_budget":True,"_limit_reason":reason,"errors":{"budget":"实际日额度/预留/分钟限速保护"},"response":[]}
        if left is not None:refusal["_remaining"]=left
        return refusal
    # Pro's direct-service 300/min, 5/s; remain below that even if requests
    # finish immediately. Respect upstream throttling without tight retries.
    if _api.get("last_request") is not None:
        wait=.25-(time.monotonic()-_api["last_request"])
        if wait>0:time.sleep(wait)
    _api["last_request"]=time.monotonic()
    _api[category] += 1
    if left is not None:
        _api["remaining"] -= 1
    if _api.get("minute_remaining") is not None:
        _api["minute_remaining"]-=1
    status, headers, body = http_get(API + path, headers={"x-apisports-key": key})
    try:
        payload = json.loads(body.decode("utf-8", "replace"))
    except json.JSONDecodeError:
        payload = {"errors": {"body": body[:180].decode("utf-8", "replace")}}
    payload["_status"] = status
    headers={k.lower():v for k,v in headers.items()}
    remaining=headers.get("x-ratelimit-requests-remaining")
    daily_limit=headers.get("x-ratelimit-requests-limit")
    minute=headers.get("x-ratelimit-remaining")
    if remaining is not None and str(remaining).isdigit():
        reported=int(remaining)
        # Respect the user's 7,500 request budget even if the subscription
        # exposes a larger limit. Direct API reports the actual daily usage.
        if daily_limit is not None and str(daily_limit).isdigit():
            reported=max(0,min(reported,7500-(int(daily_limit)-reported)))
        else:reported=min(7500,reported)
        _api["remaining"]=reported;payload["_remaining"]=reported
    if minute is not None and str(minute).isdigit():
        _api["minute_remaining"]=int(minute)
    if status==429 or (payload.get("errors") and "limit" in str(payload["errors"]).lower()):
        _api["provider_limited"]=True
        _api["limited"]=True
        _api["limit_reason"]="provider_throttled"
        _api["refusals"]=_api.get("refusals",0)+1
    elif status==200 and not payload.get("errors"):
        _api["cache"][path]=payload
    return payload


BOOK_PREF = ("Bet365", "William Hill", "Pinnacle", "Bwin", "Unibet", "1xBet")


def fetch_book_odds(fixture_id, key):
    """Three bookmaker 1X2 prices. Missing books stay absent."""
    if not fixture_id or not key:
        return None
    payload = api_get(f"/odds?fixture={fixture_id}", key)
    rows = payload.get("response") or []
    if not rows:
        return None
    found = []
    for book in rows[0].get("bookmakers") or []:
        prices = None
        for bet in book.get("bets") or []:
            if bet.get("name") not in ("Match Winner", "1X2"):
                continue
            values = {item.get("value"): num(item.get("odd")) for item in bet.get("values") or []}
            if values.get("Home") and values.get("Draw") and values.get("Away"):
                prices = {"name": book.get("name") or "", "home": values["Home"], "draw": values["Draw"], "away": values["Away"]}
                break
        if prices:
            found.append(prices)
    if not found:
        return None
    chosen = []
    for name in BOOK_PREF:
        hit = next((item for item in found if item["name"] == name), None)
        if hit and hit not in chosen:
            chosen.append(hit)
        if len(chosen) == 3:
            break
    if len(chosen) < 3:
        for item in found:
            if item not in chosen:
                chosen.append(item)
            if len(chosen) == 3:
                break
    return {"books":chosen}


def kickoff_at(match):
    return strict_time(match.get("kickoff"))

def match_started(match, now=None):
    kick=kickoff_at(match)
    return not kick or kick<=(now or now_cst())

def still_on_board(match, now=None):
    """Keep a match through kickoff so the page can mark 已开赛. Drop it after full time."""
    kick = kickoff_at(match)
    if not kick:
        return True
    current = now or now_cst()
    return kick > current - timedelta(hours=3, minutes=30)


def upcoming(matches):
    kept = []
    current = now_cst()
    for match in matches:
        kick = kickoff_at(match)
        if kick is None:
            kept.append(match)
            continue
        if still_on_board(match, current):
            match["kickoff_dt"] = kick.isoformat()
            match["started"] = kick <= current
            kept.append(match)
    return kept


def carry_started(previous, seen, now=None):
    """Lottery pages drop a match after kickoff. Keep the last scored row until full time."""
    current = now or now_cst()
    carried = {"primary": [], "secondary": [], "board": []}
    for section in carried:
        for row in previous.get(section) or []:
            key = row.get("match_no") or ""
            if not key or key in seen or not match_started(row, current) or not still_on_board(row, current):
                continue
            item = dict(row)
            item["started"] = True
            carried[section].append(item)
            seen.add(key)
    return carried


def sale_window():
    """体彩经常一次开今天和明天。窗口是北京时间今天 0 点起的两天。"""
    start = now_cst().replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=2)


def within_two_days(match):
    start, end = sale_window()
    try:
        kick = datetime.strptime(match.get("kickoff") or "", "%Y-%m-%d %H:%M").replace(tzinfo=CST)
    except ValueError:
        return False
    return start <= kick < end and kick > now_cst() - timedelta(minutes=5)


LOWER_LEAGUES = (
    "英甲", "英乙", "德丙", "德丁", "意丙", "法丙", "荷丙", "荷丁", "葡乙",
    "友谊", "热身", "女足", "女超", "女甲", "U19", "U20", "U21", "U23", "预备", "青年",
)
JUICE_LIMIT = 0.16
LIST_CAP = 15



def listable_league(name):
    """乙级、甲级和杯赛可以上榜。丙级、女足、青年赛和友谊赛不要。"""
    text = name or ""
    return not any(key in text for key in LOWER_LEAGUES)


def overround(odds):
    vals = [odds.get("home"), odds.get("draw"), odds.get("away")]
    if not all(vals):
        return None
    return sum(1 / value for value in vals) - 1


def alias_hits(chinese, english):
    target = norm_en(english)
    if not target:
        return False
    names = ALIASES.get(chinese) or []
    if chinese in ("米堡","南安普敦","谢菲联","吉维森特","葡国民"):
        return target in names
    if chinese and norm_en(chinese) and norm_en(chinese) in target:
        return True
    return any(alias in target or target in alias for alias in names)


def fetch_fixtures(key, dates):
    found = []
    errors = []
    for day in dates:
        payload = api_get(f"/fixtures?date={day}&timezone=Asia/Shanghai", key)
        if payload.get("_status") != 200 or payload.get("errors"):
            errors.append(f"{day} HTTP {payload.get('_status')} {payload.get('errors') or payload.get('message')}")
            continue
        found.extend(payload.get("response") or [])
    return found, errors


def choose_fixture(match, fixtures):
    kickoff = None
    try:
        kickoff = datetime.strptime(match["kickoff"], "%Y-%m-%d %H:%M").replace(tzinfo=CST)
    except ValueError:
        pass
    best = None
    best_gap = None
    for fixture in fixtures:
        teams = fixture.get("teams") or {}
        home = ((teams.get("home") or {}).get("name")) or ""
        away = ((teams.get("away") or {}).get("name")) or ""
        if not (alias_hits(match["home"], home) and alias_hits(match["away"], away)):
            continue
        gap = 0
        if kickoff:
            raw = ((fixture.get("fixture") or {}).get("date")) or ""
            try:
                when = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(CST)
                gap = abs((when - kickoff).total_seconds())
            except ValueError:
                gap = 10**9
            if gap > 6 * 3600:
                continue
        if best is None or gap < best_gap:
            best, best_gap = fixture, gap
    return best


# football-predictor half-life is one year, so last season still counts.
XI = math.log(2) / 365
LEAGUE_GOALS = 1.35
FIT_TTL = 18 * 3600
CUP_IDS = {2, 3, 848, 45, 48, 66, 81, 137, 143}


def tau_parts(home_goals, away_goals, lam_h, lam_a, rho):
    if home_goals == 0 and away_goals == 0:
        return 1 - lam_h * lam_a * rho, -lam_a * rho, -lam_h * rho, -lam_h * lam_a
    if home_goals == 0 and away_goals == 1:
        return 1 + lam_h * rho, rho, 0.0, lam_h
    if home_goals == 1 and away_goals == 0:
        return 1 + lam_a * rho, 0.0, rho, lam_a
    if home_goals == 1 and away_goals == 1:
        return 1 - rho, 0.0, 0.0, -1.0
    return 1.0, 0.0, 0.0, 0.0


def fit_dixon_coles(rows, now):
    """Joint Dixon-Coles fit. Attack and defence are centered at 0.

    rows are (home_id, away_id, home_goals, away_goals, kickoff).
    A higher defence number means fewer goals conceded.
    """
    prepared = []
    teams = set()
    for home_id, away_id, gh, ga, when in rows:
        if home_id is None or away_id is None or gh is None or ga is None or when is None:
            continue
        if getattr(when, "tzinfo", None) is None:
            when = when.replace(tzinfo=timezone.utc)
        age = max(0.0, (now - when).total_seconds() / 86400)
        prepared.append((home_id, away_id, int(gh), int(ga), math.exp(-XI * age)))
        teams.add(home_id)
        teams.add(away_id)
    teams = sorted(teams)
    if len(prepared) < 40 or len(teams) < 8:
        return None
    attack = {team: 0.0 for team in teams}
    defense = {team: 0.0 for team in teams}
    moment = {team: [0.0, 0.0, 0.0, 0.0] for team in teams}
    intercept, home, rho = math.log(LEAGUE_GOALS), 0.25, RHO
    mom_i, mom_h, mom_r = [0.0, 0.0], [0.0, 0.0], [0.0, 0.0]
    beta1, beta2, lr, ridge = 0.9, 0.999, 0.06, 1.5
    step_no = 0
    for _ in range(100):
        grad_a = {team: 0.0 for team in teams}
        grad_d = {team: 0.0 for team in teams}
        grad_i = grad_h = grad_r = 0.0
        for home_id, away_id, gh, ga, weight in prepared:
            eta_h = min(1.4, max(-2.2, intercept + attack[home_id] - defense[away_id] + home))
            eta_a = min(1.4, max(-2.2, intercept + attack[away_id] - defense[home_id]))
            lam_h, lam_a = math.exp(eta_h), math.exp(eta_a)
            tau, dlam, dmu, drho = tau_parts(gh, ga, lam_h, lam_a, rho)
            tau = max(tau, 1e-6)
            dll_h = (dlam / tau + gh / lam_h - 1) * lam_h
            dll_a = (dmu / tau + ga / lam_a - 1) * lam_a
            grad_i += weight * (dll_h + dll_a)
            grad_h += weight * dll_h
            grad_a[home_id] += weight * dll_h
            grad_a[away_id] += weight * dll_a
            grad_d[away_id] -= weight * dll_h
            grad_d[home_id] -= weight * dll_a
            grad_r += weight * (drho / tau)
        mean_a = sum(grad_a.values()) / len(teams)
        mean_d = sum(grad_d.values()) / len(teams)
        for team in teams:
            grad_a[team] -= mean_a + ridge * attack[team]
            grad_d[team] -= mean_d + ridge * defense[team]
        step_no += 1
        bias1 = 1 - beta1 ** step_no
        bias2 = 1 - beta2 ** step_no

        def climb(value, grad, mom):
            mom[0] = beta1 * mom[0] + (1 - beta1) * grad
            mom[1] = beta2 * mom[1] + (1 - beta2) * grad * grad
            return value + lr * (mom[0] / bias1) / (math.sqrt(mom[1] / bias2) + 1e-8)

        intercept = climb(intercept, grad_i, mom_i)
        home = climb(home, grad_h, mom_h)
        rho = climb(rho, grad_r, mom_r)
        for team in teams:
            attack[team] = climb(attack[team], grad_a[team], moment[team])
            defense_mom = [moment[team][2], moment[team][3]]
            defense[team] = climb(defense[team], grad_d[team], defense_mom)
            moment[team][2] = defense_mom[0]
            moment[team][3] = defense_mom[1]
        shift_a = sum(attack.values()) / len(teams)
        shift_d = sum(defense.values()) / len(teams)
        for team in teams:
            attack[team] -= shift_a
            defense[team] -= shift_d
        home = min(0.8, max(0.0, home))
        rho = min(0.05, max(-0.2, rho))
        intercept = min(math.log(3.2), max(math.log(0.4), intercept))
    return {
        "attack": attack,
        "defense": defense,
        "intercept": intercept,
        "home": home,
        "rho": rho,
        "matches": len(prepared),
    }


def lambdas_from_fit(fit, home_id, away_id):
    rated = rates_from_same_fit(fit, home_id, away_id)
    if not rated:
        return None
    return rated["lam_h"], rated["lam_a"], rated["rho"]


def _eta_lambdas(intercept, home_adv, rho, att_h, def_h, att_a, def_a):
    lam_h = min(3.2, max(0.2, math.exp(intercept + att_h - def_a + home_adv)))
    lam_a = min(3.2, max(0.2, math.exp(intercept + att_a - def_h)))
    return lam_h, lam_a, rho


def rates_from_same_fit(fit, home_id, away_id):
    if not fit or home_id not in fit["attack"] or away_id not in fit["attack"]:
        return None
    lam_h, lam_a, rho = _eta_lambdas(
        fit["intercept"], fit["home"], fit["rho"],
        fit["attack"][home_id], fit["defense"][home_id],
        fit["attack"][away_id], fit["defense"][away_id],
    )
    return {
        "lam_h": lam_h, "lam_a": lam_a, "rho": rho, "home_adv": fit["home"],
        "home": {"attack": fit["attack"][home_id], "defense": fit["defense"][home_id]},
        "away": {"attack": fit["attack"][away_id], "defense": fit["defense"][away_id]},
    }


def _pack_fit(fit):
    if not fit:
        return None
    return {
        "attack": {str(team): value for team, value in fit["attack"].items()},
        "defense": {str(team): value for team, value in fit["defense"].items()},
        "intercept": fit["intercept"],
        "home": fit["home"],
        "rho": fit["rho"],
        "matches": fit["matches"],
    }


def _unpack_fit(raw):
    if not raw or not raw.get("attack"):
        return None
    return {
        "attack": {int(team): value for team, value in raw["attack"].items()},
        "defense": {int(team): value for team, value in raw["defense"].items()},
        "intercept": raw["intercept"],
        "home": raw["home"],
        "rho": raw["rho"],
        "matches": raw.get("matches") or 0,
    }


def _save_compact(name, obj):
    DATA.mkdir(exist_ok=True)
    (DATA / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


class RatingBook:
    """One Dixon-Coles fit per league, from this season and the season before."""

    def __init__(self, key):
        self.key = key
        # Season scores are inputs for offline replay. Fitted parameters stay local.
        self.raw = load("league_results.json", {})
        for token, block in load("league_fixtures.json", {}).items():
            if block.get("rows") or token not in self.raw:
                self.raw[token] = block
        self.team_league = load("team_league.json", {})
        self.fits = {}
        self.dirty = False

    def save(self):
        if not self.dirty:
            return
        results = {token: {"rows": block["rows"]} for token, block in self.raw.items() if block.get("rows")}
        _save_compact("league_results.json", results)
        _save_compact("league_fixtures.json", self.raw)
        _save_compact("team_league.json", self.team_league)
        self.dirty = False

    def _rows(self, league_id, season, now):
        token = f"{league_id}-{season}"
        block = self.raw.get(token) or {}
        fresh = block.get("fetched_at") and time.time() - block["fetched_at"] < FIT_TTL and block.get("rows") is not None
        if not fresh and self.key:
            fetched = self._fetch_season(league_id, season)
            if fetched or (fetched == [] and not block.get("rows")):
                block = {"fetched_at": time.time(), "rows": fetched}
                self.raw[token] = block
                self.dirty = True
        rows = []
        for item in block.get("rows") or []:
            try:
                when = datetime.fromisoformat(item["t"])
            except (TypeError, ValueError):
                continue
            rows.append((item["h"], item["a"], item["gh"], item["ga"], when))
        return rows

    def _fetch_season(self, league_id, season):
        rows = []
        page = 1
        while page <= 40:
            payload = api_get(f"/fixtures?league={league_id}&season={season}&status=FT&page={page}", self.key)
            errors = payload.get("errors")
            if errors and page == 1 and "page" in json.dumps(errors).lower():
                payload = api_get(f"/fixtures?league={league_id}&season={season}&status=FT", self.key)
                page = 99
            if payload.get("_status") != 200 and not payload.get("response"):
                return None
            for fixture in payload.get("response") or []:
                goals = fixture.get("goals") or {}
                teams = fixture.get("teams") or {}
                gh, ga = goals.get("home"), goals.get("away")
                home_id = (teams.get("home") or {}).get("id")
                away_id = (teams.get("away") or {}).get("id")
                raw = ((fixture.get("fixture") or {}).get("date")) or ""
                if gh is None or ga is None or not home_id or not away_id or not raw:
                    continue
                rows.append({"h": home_id, "a": away_id, "gh": gh, "ga": ga, "t": raw})
            total = ((payload.get("paging") or {}).get("total")) or 1
            if page >= total:
                break
            page += 1
        return rows

    def fit(self, league_id, season, now):
        if not league_id or season is None:
            return None
        token = f"{league_id}-{season}"
        if token in self.fits:
            return self.fits[token]
        current = self.raw.get(token) or {}
        previous_rows = self._rows(league_id, season - 1, now)
        current_rows = self._rows(league_id, season, now)
        row_n = len(previous_rows) + len(current_rows)
        cached = _unpack_fit(current.get("combined_fit"))
        fresh = current.get("fetched_at") and time.time() - current["fetched_at"] < FIT_TTL
        if cached and current.get("combined_n") == row_n and fresh:
            self.fits[token] = cached
            return cached
        fit = fit_dixon_coles(previous_rows + current_rows, now)
        current = self.raw.get(token) or current
        current["combined_fit"] = _pack_fit(fit)
        current["combined_n"] = row_n
        self.raw[token] = current
        self.dirty = True
        self.fits[token] = fit
        return fit

    def domestic(self, team_id, season):
        token = f"{team_id}-{season}"
        if token in self.team_league:
            return self.team_league[token] or None
        if not self.key or season is None:
            return None
        payload = api_get(f"/leagues?team={team_id}&season={season}", self.key)
        chosen = None
        for item in payload.get("response") or []:
            league = item.get("league") or {}
            if (league.get("type") or "").lower() == "cup":
                continue
            league_id = league.get("id")
            if not league_id:
                continue
            if league_id in FOCUS_LEAGUE_IDS and league_id not in CUP_IDS:
                chosen = league_id
                break
            if chosen is None:
                chosen = league_id
        self.team_league[token] = chosen
        self.dirty = True
        return chosen

    def rates(self, fixture, now):
        league = (fixture or {}).get("league") or {}
        teams = (fixture or {}).get("teams") or {}
        league_id, season = league.get("id"), league.get("season")
        home_id = (teams.get("home") or {}).get("id")
        away_id = (teams.get("away") or {}).get("id")
        if not home_id or not away_id:
            return None
        cup = (league.get("type") or "").lower() == "cup" or league_id in CUP_IDS
        if not cup:
            rated = rates_from_same_fit(self.fit(league_id, season, now), home_id, away_id)
            if rated:
                return rated
        home_league = self.domestic(home_id, season)
        away_league = self.domestic(away_id, season)
        home_fit = self.fit(home_league, season, now)
        away_fit = self.fit(away_league, season, now) if away_league != home_league else home_fit
        if not home_fit or not away_fit:
            return None
        if home_id not in home_fit["attack"] or away_id not in away_fit["attack"]:
            return None
        if home_league == away_league:
            return rates_from_same_fit(home_fit, home_id, away_id)
        intercept = (home_fit["intercept"] + away_fit["intercept"]) / 2
        rho = (home_fit["rho"] + away_fit["rho"]) / 2
        lam_h, lam_a, rho = _eta_lambdas(
            intercept, home_fit["home"], rho,
            home_fit["attack"][home_id], home_fit["defense"][home_id],
            away_fit["attack"][away_id], away_fit["defense"][away_id],
        )
        return {
            "lam_h": lam_h, "lam_a": lam_a, "rho": rho, "home_adv": home_fit["home"],
            "home": {"attack": home_fit["attack"][home_id], "defense": home_fit["defense"][home_id]},
            "away": {"attack": away_fit["attack"][away_id], "defense": away_fit["defense"][away_id]},
        }


ROLE_CUT = {"Goalkeeper": 0.08, "Attacker": 0.05, "Defender": 0.03, "Midfielder": 0.02}
ROLE_CN = {"Goalkeeper": "门将", "Attacker": "前锋", "Defender": "后卫", "Midfielder": "中场"}


def squad_roles(team_id, key, cache):
    if team_id in cache:
        return cache[team_id]
    roles = {}
    try:
        payload = api_get(f"/players/squads?team={team_id}", key)
        for block in payload.get("response") or []:
            for player in block.get("players") or []:
                pos = player.get("position") or ""
                if player.get("id"):
                    roles[player["id"]] = pos
                if player.get("name"):
                    roles[player["name"]] = pos
    except Exception:
        roles = {}
    cache[team_id] = roles
    return roles


def cut_roles(lam, missing, roles):
    """Haircut only goalkeepers, attackers, defenders and midfielders. Unknown names are left out."""
    cut = 0.0
    notes = []
    for pid, name in missing:
        pos = roles.get(pid) or roles.get(name) or ""
        amount = ROLE_CUT.get(pos, 0)
        if not amount:
            continue
        cut += amount
        notes.append(f"{name}（{ROLE_CN.get(pos, pos)}）")
    return lam * max(0.90, 1 - cut), notes


def _as_cst(when):
    if when is None:
        return None
    if getattr(when, "tzinfo", None) is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(CST)


def league_history(book, fixture, now):
    """Finished league rows already cached for Dixon-Coles. Empty if the fit has no sample."""
    if not book or not fixture:
        return []
    league = fixture.get("league") or {}
    teams = fixture.get("teams") or {}
    league_id, season = league.get("id"), league.get("season")
    home_id = (teams.get("home") or {}).get("id")
    away_id = (teams.get("away") or {}).get("id")
    cup = (league.get("type") or "").lower() == "cup" or league_id in CUP_IDS
    if not cup and league_id and season is not None:
        return book._rows(league_id, season - 1, now) + book._rows(league_id, season, now)
    rows = []
    for team_id in (home_id, away_id):
        domestic = book.domestic(team_id, season) if team_id else None
        if domestic and season is not None:
            rows.extend(book._rows(domestic, season - 1, now) + book._rows(domestic, season, now))
    return rows


def build_elo(rows):
    elo = {}
    ordered = sorted((row for row in rows if row[4] is not None), key=lambda row: row[4])
    for home_id, away_id, gh, ga, _when in ordered:
        if home_id is None or away_id is None or gh is None or ga is None:
            continue
        elo.setdefault(home_id, 1500.0)
        elo.setdefault(away_id, 1500.0)
        expect = 1 / (1 + 10 ** ((elo[away_id] - (elo[home_id] + 60)) / 400))
        score = 1.0 if gh > ga else 0.5 if gh == ga else 0.0
        elo[home_id] += 20 * (score - expect)
        elo[away_id] += 20 * ((1 - score) - (1 - expect))
    return elo


def side_form(rows, team_id, before, home_only=None, limit=5):
    picked = []
    for home_id, away_id, gh, ga, when in rows:
        when = _as_cst(when)
        if not when or when >= before or team_id not in (home_id, away_id):
            continue
        is_home = home_id == team_id
        if home_only is True and not is_home:
            continue
        if home_only is False and is_home:
            continue
        gf, ga_ = (gh, ga) if is_home else (ga, gh)
        points = 3 if gf > ga_ else 1 if gf == ga_ else 0
        picked.append((when, points, gf, ga_))
    picked.sort(key=lambda item: item[0])
    return picked[-limit:]


def form_text(label, games):
    if not games:
        return f"{label}暂无"
    points = sum(item[1] for item in games)
    gf = sum(item[2] for item in games)
    ga = sum(item[3] for item in games)
    return f"{label}近{len(games)}场{points}分，进{gf}失{ga}"


def team_recent_kicks(team_id, key, cache):
    if not team_id or not key:
        return []
    if team_id in cache:
        return cache[team_id]
    kicks = []
    try:
        payload = api_get(f"/fixtures?team={team_id}&last=8", key)
        for fixture in payload.get("response") or []:
            status = (((fixture.get("fixture") or {}).get("status") or {}).get("short")) or ""
            if status not in {"FT", "AET", "PEN"}:
                continue
            raw = ((fixture.get("fixture") or {}).get("date")) or ""
            try:
                kicks.append(datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(CST))
            except ValueError:
                continue
    except Exception:
        kicks = []
    cache[team_id] = kicks
    return kicks


def rest_days(team_id, kickoff, key, cache, rows):
    before = kickoff
    kicks = [when for when in team_recent_kicks(team_id, key, cache) if when < before]
    source = "近期赛程"
    if not kicks:
        source = "联赛完场"
        for home_id, away_id, _gh, _ga, when in rows:
            when = _as_cst(when)
            if when and when < before and team_id in (home_id, away_id):
                kicks.append(when)
    if not kicks:
        return None, "休息天数暂无"
    last = max(kicks)
    days = (before.date() - last.date()).days
    return days, f"休息{days}天（{source}）"


def h2h_games(book, home_id, away_id, before, key):
    found = []
    if book:
        for block in book.raw.values():
            for item in block.get("rows") or []:
                if {item.get("h"), item.get("a")} != {home_id, away_id}:
                    continue
                try:
                    when = datetime.fromisoformat(item["t"]).astimezone(CST)
                except (KeyError, TypeError, ValueError):
                    continue
                if when < before:
                    found.append((when, item.get("h"), item.get("gh"), item.get("ga")))
    if len(found) < 1 and key and home_id and away_id:
        try:
            payload = api_get(f"/fixtures/headtohead?h2h={home_id}-{away_id}&last=5", key)
            for fixture in payload.get("response") or []:
                status = (((fixture.get("fixture") or {}).get("status") or {}).get("short")) or ""
                if status not in {"FT", "AET", "PEN"}:
                    continue
                raw = ((fixture.get("fixture") or {}).get("date")) or ""
                goals = fixture.get("goals") or {}
                teams = fixture.get("teams") or {}
                try:
                    when = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(CST)
                except ValueError:
                    continue
                if when < before and goals.get("home") is not None and goals.get("away") is not None:
                    found.append((when, (teams.get("home") or {}).get("id"), goals.get("home"), goals.get("away")))
        except Exception:
            pass
    found.sort(key=lambda item: item[0])
    uniq = []
    seen = set()
    for item in found:
        token = item[0].isoformat()
        if token in seen:
            continue
        seen.add(token)
        uniq.append(item)
    return uniq[-5:]


def prematch_adjust(book, fixture, home_id, away_id, kickoff_text, key, recent_cache, lam_h, lam_a):
    """Small pre-match corrections. Missing samples stay textual and do not invent a score."""
    note = {"lam_h": lam_h, "lam_a": lam_a, "grade_adj": 0, "text": "", "home_elo": None, "away_elo": None, "same_league": False}
    try:
        kickoff = datetime.strptime(kickoff_text, "%Y-%m-%d %H:%M").replace(tzinfo=CST)
    except ValueError:
        note["text"] = "开球时间无法对齐，休息、近况和交锋未计入。"
        return note
    now = now_cst()
    rows = league_history(book, fixture, now)
    league = (fixture or {}).get("league") or {}
    cup = (league.get("type") or "").lower() == "cup" or league.get("id") in CUP_IDS
    note["same_league"] = not cup
    home_rest, home_rest_text = rest_days(home_id, kickoff, key, recent_cache, rows)
    away_rest, away_rest_text = rest_days(away_id, kickoff, key, recent_cache, rows)
    if home_rest is not None and home_rest < 3:
        lam_h *= 0.97
        note["grade_adj"] -= 2
    elif home_rest is not None and home_rest > 6:
        note["grade_adj"] -= 1
    if away_rest is not None and away_rest < 3:
        lam_a *= 0.97
        note["grade_adj"] -= 2
    elif away_rest is not None and away_rest > 6:
        note["grade_adj"] -= 1
    cutoff = min(now, kickoff)
    games = list(dict.fromkeys(r for r in rows if _as_cst(r[4]) and _as_cst(r[4]) < cutoff))
    recent = [side_form(games,t,cutoff) for t in (home_id,away_id)]
    note["form_signal"] = match_analysis.form_signal(*recent)
    note["profiles"] = []
    for matches, rest in zip(recent,(home_rest,away_rest)):
        profile = {"games":len(matches)}
        if rest is not None:
            profile["rest"] = rest
        if len(matches)>=3:
            profile["form"] = mean(comparison.clip(g[2]-g[3]) for g in matches)
        note["profiles"].append(profile)
    note["hist_games"] = games
    home_home = side_form(rows, home_id, kickoff, True)
    away_away = side_form(rows, away_id, kickoff, False)
    if len(home_home) >= 3 and len(away_away) >= 3:
        home_ppg = sum(item[1] for item in home_home) / len(home_home)
        away_ppg = sum(item[1] for item in away_away) / len(away_away)
        if home_ppg - away_ppg >= 1.0:
            lam_h *= 1.03
            lam_a *= 0.98
            note["grade_adj"] += 2
        elif away_ppg - home_ppg >= 1.0:
            lam_a *= 1.03
            lam_h *= 0.98
            note["grade_adj"] -= 2
    meetings = h2h_games(book, home_id, away_id, kickoff, key)
    h2h_text = "直接交锋暂无"
    if meetings:
        home_wins = draws = away_wins = 0
        for _when, host, gh, ga in meetings:
            home_goals, away_goals = (gh, ga) if host == home_id else (ga, gh)
            if home_goals > away_goals:
                home_wins += 1
            elif home_goals == away_goals:
                draws += 1
            else:
                away_wins += 1
        h2h_text = f"直接交锋近{len(meetings)}场，主队{home_wins}胜{draws}平{away_wins}负"
        if len(meetings) >= 3:
            if home_wins - away_wins >= 2:
                lam_h *= 1.02
                note["grade_adj"] += 1
            elif away_wins - home_wins >= 2:
                lam_a *= 1.02
                note["grade_adj"] -= 1
    if note["same_league"] and rows:
        elo = build_elo(rows)
        note["home_elo"] = elo.get(home_id)
        note["away_elo"] = elo.get(away_id)
    note["lam_h"], note["lam_a"] = lam_h, lam_a
    note["grade_adj"] = max(-6, min(6, note["grade_adj"]))
    note["text"] = (
        f"休息：主队{home_rest_text}，客队{away_rest_text}。"
        f"主客场：{form_text('主队主场', home_home)}；{form_text('客队客场', away_away)}。"
        f"{h2h_text}，只作说明和微调。"
    )
    return note


def elo_compare(prematch, model_top):
    home_elo, away_elo = prematch.get("home_elo"), prematch.get("away_elo")
    if home_elo is None or away_elo is None:
        return "ELO：样本不足或不是同一联赛，不和 Dixon-Coles 对比。", 0
    gap = (home_elo + 60) - away_elo
    expect = 1 / (1 + 10 ** (-gap / 400))
    if gap >= 40:
        elo_top = "主胜"
    elif gap <= -40:
        elo_top = "客胜"
    else:
        elo_top = "接近"
    text = f"球队实力 ELO：主队{home_elo:.0f}，客队{away_elo:.0f}，主场修正后主队预期得分{expect:.2f}。"
    if not model_top or elo_top == "接近":
        return text + "双方接近，不改方向。", 0
    if elo_top == model_top:
        return text + f"ELO 与 Dixon-Coles 同看{model_top}。", 2
    return text + f"ELO 看{elo_top}，Dixon-Coles 看{model_top}，只作对照，不替换 20/80。", -2


def strength_text(table, home_id, away_id, home_rate, away_rate, prematch):
    home, away = table_row(table, home_id), table_row(table, away_id)
    bits = ["球队实力："]
    if home:
        bits.append(f"主队第{home.get('rank')}名{home.get('points')}分")
    else:
        bits.append("主队积分暂无")
    if away:
        bits.append(f"，客队第{away.get('rank')}名{away.get('points')}分")
    else:
        bits.append("，客队积分暂无")
    if home_rate and away_rate:
        bits.append(
            f"。进攻防守：主队{home_rate['attack']:+.2f}/{home_rate['defense']:+.2f}，"
            f"客队{away_rate['attack']:+.2f}/{away_rate['defense']:+.2f}"
        )
    if prematch.get("home_elo") is not None and prematch.get("away_elo") is not None:
        bits.append(f"。ELO {prematch['home_elo']:.0f} 对 {prematch['away_elo']:.0f}")
    bits.append("。")
    return "".join(bits)


def poisson(k, lam):
    return math.exp(-lam) * lam**k / math.factorial(k)


def tau(home_goals, away_goals, lam_h, lam_a, rho=RHO):
    if home_goals == 0 and away_goals == 0:
        return 1 - lam_h * lam_a * rho
    if home_goals == 0 and away_goals == 1:
        return 1 + lam_h * rho
    if home_goals == 1 and away_goals == 0:
        return 1 + lam_a * rho
    if home_goals == 1 and away_goals == 1:
        return 1 - rho
    return 1.0


def score_matrix(lam_h, lam_a, rho=RHO):
    home = draw = away = 0.0
    for hg in range(7):
        for ag in range(7):
            weight = poisson(hg, lam_h) * poisson(ag, lam_a) * max(0.01, tau(hg, ag, lam_h, lam_a, rho))
            if hg > ag:
                home += weight
            elif hg == ag:
                draw += weight
            else:
                away += weight
    total = home + draw + away
    if total <= 0:
        return None
    return home / total, draw / total, away / total




def devig(odds):
    home, draw, away = odds.get("home"), odds.get("draw"), odds.get("away")
    if not home or not draw or not away:
        return None
    inverse = (1 / home, 1 / draw, 1 / away)
    total = sum(inverse)
    return tuple(part / total for part in inverse)


def to_points(triple):
    raw = [max(0, round(part * 100)) for part in triple]
    drift = 100 - sum(raw)
    raw[raw.index(max(raw))] += drift
    return {"主胜": raw[0], "平": raw[1], "客胜": raw[2]}


def top_two(points):
    ranked = sorted(points.items(), key=lambda item: -item[1])
    return [ranked[0][0], ranked[1][0]]


def rank_triple(triple):
    names = ("主胜", "平", "客胜")
    order = sorted(range(3), key=lambda index: -triple[index])
    return [names[index] for index in order]


# Published log-loss blends against a real price put a results model at about
# 0.20 (consensus close) to 0.24 (Bundesliga close). Against Pinnacle close the
# fitted weight is often 0. 0.20 is the highest weight that still improved on
# the market in a walk-forward test. 体彩 is softer than that close, but this
# Dixon-Coles fit is also weaker than those models, so the two shifts cancel.
MODEL_WEIGHT = 0.20


def blend_triple(model, market):
    return tuple(MODEL_WEIGHT * left + (1 - MODEL_WEIGHT) * right for left, right in zip(model, market))


def round_number(text):
    numbers = re.findall(r"\d+", text or "")
    return int(numbers[-1]) if numbers else None


def league_table(fixture, key, cache):
    league = (fixture or {}).get("league") or {}
    league_id, season = league.get("id"), league.get("season")
    if not league_id or season is None:
        return []
    token = f"{league_id}-{season}"
    if token not in cache:
        payload = api_get(f"/standings?league={league_id}&season={season}", key)
        rows = []
        for block in payload.get("response") or []:
            groups = ((block.get("league") or {}).get("standings") or [])
            if groups and isinstance(groups[0], list):
                rows = groups[0]
            elif groups and isinstance(groups[0], dict):
                rows = groups
            if rows:
                break
        cache[token] = rows
    return cache[token]


def table_row(table, team_id):
    for row in table or []:
        if ((row.get("team") or {}).get("id")) == team_id:
            return row
    return None


def played_of(row):
    played = ((row.get("all") or {}).get("played"))
    return played if isinstance(played, int) else None


def max_points(points, remaining, result):
    if remaining is None:
        return None
    if remaining <= 0:
        return points
    bonus = {"win": 3, "draw": 1, "loss": 0}[result]
    return points + bonus + 3 * (remaining - 1)


def survival_need(row, safety_points, total_games):
    """What this match is worth for staying above the current safety line.

    The line is the points of the last team outside the drop zone, assuming that
    team adds no more points. It is not a guess about future results.
    """
    played = played_of(row)
    if played is None or total_games is None or safety_points is None:
        return "unknown", "剩余场次或安全线不齐，不写必须赢"
    remaining = total_games - played
    if remaining <= 0:
        return "none", "联赛场次已踢完，本场不按保级公式"
    points = row.get("points") or 0
    after_loss = max_points(points, remaining, "loss")
    after_draw = max_points(points, remaining, "draw")
    after_win = max_points(points, remaining, "win")
    if after_win is not None and after_win < safety_points:
        return "doomed", f"全胜也只有{after_win}分，已经追不上安全线{safety_points}分，本场保级无望。"
    if after_draw < safety_points:
        return "must_win", f"必须赢才追得上安全线（平这场后全胜也只有{after_draw}分，安全线现为{safety_points}分）。"
    if after_loss < safety_points:
        return "must_draw", f"不能输，平局仍追得上（输这场后全胜只有{after_loss}分，安全线现为{safety_points}分）。"
    return "none", f"输这场后全胜仍有{after_loss}分，不低于现在的安全线{safety_points}分。"


def match_context(table, home_id, away_id, league_name, round_text, single):
    """Collected match type, stage, table and survival math. No invented stakes."""
    home, away = table_row(table, home_id), table_row(table, away_id)
    stage = f"{league_name or '未知赛事'} {round_text or '轮次未标明'}"
    if not home or not away:
        return 0, {"home": "unknown", "away": "unknown"}, f"{stage}。没有这两队的积分榜，不判断保级或必须赢。"
    size = len(table)
    played_values = [played_of(row) for row in table]
    if size < 8 or any(value is None for value in played_values) or max(played_values) - min(played_values) > 4:
        return 0, {"home": "unknown", "away": "unknown"}, f"{stage}。不是完整、齐整的联赛积分榜，不套保级公式。"
    total_games = 2 * (size - 1)
    drop_rows = [row for row in table if "relegat" in (row.get("description") or "").lower()]
    if not drop_rows:
        return 0, {"home": "unknown", "away": "unknown"}, (
            f"{stage}。已赛约{min(played_values)}到{max(played_values)}场，联赛共{total_games}轮。"
            "接口没有标明降级区，不写必须赢或必须平。"
        )
    drop_n = len(drop_rows)
    safe_rank = size - drop_n
    safe_row = next((row for row in table if row.get("rank") == safe_rank), None)
    safety_points = None if not safe_row else (safe_row.get("points") or 0)
    needs = {}
    lines = [
        f"{stage}。双循环共{total_games}轮，降级区{drop_n}队，安全线是第{safe_rank}名的{safety_points}分。",
        f"主队第{home.get('rank')}名{home.get('points')}分，已赛{played_of(home)}场。",
        f"客队第{away.get('rank')}名{away.get('points')}分，已赛{played_of(away)}场。",
    ]
    for side, row in (("home", home), ("away", away)):
        code, sentence = survival_need(row, safety_points, total_games)
        needs[side] = code
        lines.append(("主队" if side == "home" else "客队") + sentence)
    motive_adj = 0
    if single == "主胜" and needs["home"] == "must_win":
        motive_adj = 8
    elif single == "客胜" and needs["away"] == "must_win":
        motive_adj = 8
    elif single == "平" and "must_win" in needs.values():
        motive_adj = -8
    elif single == "主胜" and needs["home"] == "must_draw":
        motive_adj = 4
    elif single == "客胜" and needs["away"] == "must_draw":
        motive_adj = 4
    elif single == "平" and "must_draw" in needs.values() and "must_win" not in needs.values():
        motive_adj = 6
    if needs.get("away") == "doomed" and single == "主胜":
        motive_adj -= 6
        lines.append("客队保级无望，主队首发可能不上重要球员。")
    elif needs.get("home") == "doomed" and single == "客胜":
        motive_adj -= 6
        lines.append("主队保级无望，客队首发可能不上重要球员。")
    elif "doomed" in needs.values() and single == "平":
        motive_adj += 4
        lines.append("有一边已经保级无望，强队可能轮换，平局比纸面实力更常见。")
    return motive_adj, needs, "".join(lines)


def rest_stars(lam_h, lam_a, needs):
    """A strong side often rests key players when the opponent can no longer stay up."""
    if not lam_h or not lam_a:
        return lam_h, lam_a, ""
    if needs.get("away") == "doomed" and lam_h > lam_a + 0.15:
        return lam_h * 0.90, lam_a, "客队已保级无望，主队可能轮换重要球员，主队进球率下调一成。"
    if needs.get("home") == "doomed" and lam_a > lam_h + 0.15:
        return lam_h, lam_a * 0.90, "主队已保级无望，客队可能轮换重要球员，客队进球率下调一成。"
    return lam_h, lam_a, ""


LABEL_ODDS = {"主胜": "home", "平": "draw", "客胜": "away"}


def weather_for(city, kickoff, geo_cache):
    if not city:
        return None, "无球场城市"
    if city not in geo_cache:
        query = urllib.parse.urlencode({"name": city, "count": 1, "language": "en"})
        status, _headers, body = http_get("https://geocoding-api.open-meteo.com/v1/search?" + query)
        if status != 200:
            return None, "天气坐标暂不可用"
        payload = json.loads(body.decode("utf-8", "replace"))
        results = payload.get("results") or []
        if not results:
            geo_cache[city] = None
        else:
            geo_cache[city] = {"lat": results[0]["latitude"], "lon": results[0]["longitude"]}
        save("geo_cache.json", geo_cache)
    point = geo_cache.get(city)
    if not point:
        return None, "没有匹配到球场坐标"
    try:
        when = datetime.strptime(kickoff, "%Y-%m-%d %H:%M")
    except ValueError:
        return None, "开赛时间无法对齐天气"
    params = urllib.parse.urlencode({
        "latitude": point["lat"], "longitude": point["lon"],
        "hourly": "temperature_2m,precipitation,weather_code,wind_speed_10m",
        "timezone": "Asia/Shanghai",
        "start_date": when.date().isoformat(), "end_date": when.date().isoformat(),
    })
    status, _headers, body = http_get("https://api.open-meteo.com/v1/forecast?" + params)
    if status != 200:
        return None, "天气预报暂不可用"
    hourly = (json.loads(body.decode("utf-8", "replace")).get("hourly") or {})
    times = hourly.get("time") or []
    stamp = when.strftime("%Y-%m-%dT%H:00")
    if stamp not in times:
        return None, "开赛小时没有天气"
    index = times.index(stamp)
    temp = hourly["temperature_2m"][index]
    rain = hourly["precipitation"][index] or 0
    code = hourly["weather_code"][index]
    wind = hourly["wind_speed_10m"][index] or 0
    if code in (0,):
        state = "晴"
    elif code in (1, 2, 3):
        state = "多云"
    elif code in (45, 48):
        state = "雾"
    elif code in (71, 73, 75, 77, 85, 86):
        state = "降雪"
    elif code in (95, 96, 99) or rain >= 4:
        state = "中到大雨"
    elif code in (51, 53, 55, 61, 63, 80, 81):
        state = "小雨"
    else:
        state = "阴"
    harsh = state in ("中到大雨", "降雪") or wind >= 35 or temp <= 0
    return {"temp": temp, "state": state, "wind": wind, "harsh": harsh, "label": f"{round(temp)}°C {state}"}, ""


def fmt_move(current, base):
    if not current or not base:
        return None
    return (current - base) / base


def move_label(target_key,state):
    """Verify observed quote movement, not safety or probability of a result.

    A low price is not evidence of stability. Three strictly ordered snapshots
    are required; both directions of large movement invalidate a stable label.
    """
    if not isinstance(state,dict):return "稳定性未核实",False
    c,o,p=(state.get(k) if isinstance(state.get(k),dict) else {} for k in ("current","opening","previous"))
    ct,ot,pt=(strict_time(x.get("ts")) for x in (c,o,p))
    if ct is None:return "稳定性未核实",False
    def price_ok(x):
        return type(x.get(target_key)) in (int,float) and math.isfinite(x[target_key]) and x[target_key]>1
    if not price_ok(c):return "稳定性未核实",False
    opened=bool(ot and ot<ct and price_ok(o))
    recent=bool(pt and pt<ct and ct-pt<=timedelta(hours=1) and price_ok(p))
    a=fmt_move(c[target_key],o[target_key]) if opened else None
    b=fmt_move(c[target_key],p[target_key]) if recent else None
    def exceeds(delta,limit):
        # Preserve strict > thresholds at decimal-quote boundaries despite float rounding.
        return delta is not None and delta>limit and not math.isclose(delta,limit,rel_tol=1e-12,abs_tol=1e-12)
    rising=bool(exceeds(a,.08) or exceeds(b,.05))
    falling=bool(exceeds(-a if a is not None else None,.08) or exceeds(-b if b is not None else None,.05))
    danger=rising or falling
    complete=bool(opened and recent and ot<pt<ct)
    detail=" · ".join(([f"较首次 {a*100:+.1f}%"] if a is not None else [])+([f"近{round((ct-pt).total_seconds()/60)}分钟 {b*100:+.1f}%"] if b is not None else []))
    if rising and falling:tag="高危双向波动"
    elif rising:tag="高危升水"
    elif falling:tag="高危降水"
    elif complete:tag="稳定已核实"
    else:tag="稳定性未核实"
    return tag+(" · "+detail if detail else ""),danger


def remember(history, track, row):
    if track=="parlays":
        legs=row.get("legs") or []
        if not legs or not all(valid_lock(x) for x in legs) or len({x["official_match_id"] for x in legs})!=len(legs):return
        row={**row,**META,"locked_at":max(x["locked_at"] for x in legs),"cutoff":min(x["cutoff"] for x in legs)}
    elif not valid_lock(row):return
    bucket = history.setdefault(track, [])
    if any(item.get("id") == row["id"] for item in bucket):return
    if track in ("primary","secondary") and any(r.get("official_match_id")==row.get("official_match_id") for name in ("primary","secondary") for r in history.get(name,[])):return
    bucket.append(row)

def remember_day(history,row):
    if not valid_lock(row):return
    bucket=history.setdefault("listed",[])
    if not any(x.get("official_match_id")==row.get("official_match_id") for x in bucket):bucket.append(row)


def batch_stats(rows, size=10, hit_key="hit"):
    settled = sorted((row for row in rows if row.get("settled") and not row.get("void")), key=lambda row: row.get("kickoff") or "")
    hits = sum(1 for row in settled if row.get(hit_key))
    total = len(settled)
    batches = []
    for index in range(0, len(settled), size):
        chunk = settled[index:index + size]
        if len(chunk) < size:
            break
        chunk_hits = sum(1 for row in chunk if row.get(hit_key))
        batches.append({"batch_no": index // size + 1, "hits": chunk_hits, "size": size, "rate": round(chunk_hits / size * 100, 1)})
    progress = None
    if total % size:
        chunk = settled[-(total % size):]
        chunk_hits = sum(1 for row in chunk if row.get(hit_key))
        progress = {"batch_no": total // size + 1, "completed": len(chunk), "size": size, "hits": chunk_hits}
    full = len(batches) * size
    full_hits = sum(item["hits"] for item in batches)
    return {
        "settled": total,
        "hits": hits,
        "rate": round(full_hits / full * 100, 1) if full else None,
        "batches": batches,
        "progress": progress,
    }


FOCUS_LEAGUE_IDS = {
    39: "英超", 40: "英冠",
    140: "西甲", 141: "西乙",
    135: "意甲", 136: "意乙",
    78: "德甲", 79: "德乙",
    61: "法甲", 62: "法乙",
    88: "荷甲", 89: "荷乙",
    94: "葡超", 144: "比甲", 179: "苏超", 203: "土超",
    98: "日职联", 99: "日职乙", 292: "韩K联",
    253: "美职联", 188: "澳超",
    2: "欧冠", 3: "欧联", 848: "欧协联",
    45: "足总杯", 48: "英联赛杯", 66: "法国杯", 81: "德国杯",
    137: "意大利杯", 143: "国王杯",
}
def result_label(home_goals, away_goals):
    if home_goals > away_goals:
        return "主胜"
    if home_goals == away_goals:
        return "平"
    return "客胜"


def record_sale(history, rows, day):
    records=history.setdefault("sale",[])
    known={str(r.get("official_match_id")) for r in records}
    for row in rows:
        now=now_cst();meta=lock_meta(row,now)
        fid=row.get("api_fixture_id");dual=row.get("dual") or row.get("pick") or [];single=row.get("single_pick") or row.get("pick") or []
        if not meta or not fid or not single or len(dual)!=2 or str(meta["official_match_id"]) in known:continue
        saved={**meta,"date":row.get("date") or day,"single":single[0],"dual":list(dual),"odds":dict(row["odds"]),"points":dict(row.get("points") or {}),"single_allowed":row.get("single") is True,"combo_allowed":row.get("combo_allowed") is True}
        if isinstance(row.get("external_quote_audit"),dict):saved["external_quote_audit"]=dict(row["external_quote_audit"])
        if isinstance(row.get("external_market_evidence"),dict):saved["external_market_evidence"]=dict(row["external_market_evidence"])
        # This archive resides in the public data file. The only new values
        # are derived probabilities already present in public(board) when the
        # source publication authorization is explicitly enabled. Never add
        # raw player, lineup, book, profile, or private service inputs here.
        if os.environ.get("MATCHPREDICT_PUBLIC_DATA_AUTHORIZED")=="true" and valid_lock(saved):
            def public_vector(name):
                value=row.get(name)
                return dict(value) if (isinstance(value,dict) and set(value)==set(comparison.LABELS) and all(type(p)is int and 0<=p<=100 for p in value.values()) and sum(value.values())==100) else None
            independent,market,combined=(public_vector(name) for name in ("model_points","market_points","points"))
            implied=devig(saved["odds"])
            if independent is not None and market is not None and combined is not None and implied is not None and market==to_points(implied):
                saved.update(model_points=independent,market_points=market,points=combined,
                    probability_archive={"schema":"v150-public-three-vectors-v1","unit":"integer_percent",
                        "model_points_source":"standalone_direction_model","market_points_source":"published_official_odds_devig_rounded",
                        "points_source":"seven_dimension_combined","captured_at":meta["locked_at"],
                        **{k:meta[k] for k in ("official_match_id","api_fixture_id","quote_at","sale_source_at","forecast_at","forecast_version","forecast_revision","locked_at","research_epoch","epoch_started_at")}})
        # Separate external-only research cohort; no influence on legacy score,
        # selections, simulated allocations, or the official settlement price.
        from external_consensus_research import archive as archive_external_consensus
        research=archive_external_consensus(row,saved,now)
        if research is not None:saved["external_consensus_research"]=research
        records.append(saved)
        known.add(str(meta["official_match_id"]))


def recover_missing(history, key, now):
    """Use at most one additional date per full scan, never infer missing results."""
    if not key:
        return
    pending = {}
    for r in history.get("draws", []):
        if r.get("api_fixture_id") or r.get("result") or r.get("void"):
            continue
        kick = kickoff_at(r)
        if not kick or not timedelta(hours=3) <= now-kick <= timedelta(days=30):
            continue
        pending.setdefault(r["kickoff"][:10], []).append(r)
    if not pending:
        return
    attempted = history.setdefault("repair_dates", {})
    day = min(pending, key=lambda d:attempted.get(d,""))
    if attempted.get(day)==now.date().isoformat():
        return
    try:
        fixtures, errors = fetch_fixtures(key,[day])
        if errors:
            return
        attempted[day] = now.date().isoformat()
        for r in pending[day]:
            hits=set()
            for f in fixtures:
                if not choose_fixture(r,[f]):
                    continue
                info=f["fixture"]
                when=datetime.fromisoformat(info["date"].replace("Z","+00:00")).astimezone(CST)
                if when==kickoff_at(r) and info.get("id"):
                    hits.add(info["id"])
            if len(hits)==1:
                r["api_fixture_id"]=hits.pop()
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print("Draw recovery skipped",day,type(exc).__name__)


def record_draws(history,rows):
    draws=history.setdefault("draws",[])
    known={r.get("official_match_id") for r in draws}
    for row in rows:
        meta=lock_meta(row,now_cst())
        if not meta or not meta.get("api_fixture_id") or not row.get("pick") or meta["official_match_id"] in known:continue
        draws.append({**meta,"league":row.get("league"),"odds":dict(row["odds"]),"odds_at":meta["quote_at"]})
        known.add(meta["official_match_id"])


def capture_slip_prices(history, board, now):
    """Keep the first available pre-kickoff quotes for manual replay."""
    def identity(row):
        return tuple(row.get(k) for k in ("kickoff", "match_no", "home", "away"))

    draws = {identity(r): r for r in history.get("draws", [])}
    for group in ("board", "primary", "secondary", "goal_fixtures"):
        for row in board.get(group) or []:
            record = draws.get(identity(row))
            if not record or record.get("result") or record.get("void") or not forecast_ready(row,now):
                continue
            if not kickoff_at(row) or match_started(row, now):
                continue
            if row.get("league") and not record.get("league"):
                record["league"] = row["league"]
            if row.get("odds") and not record.get("odds"):
                record["odds"] = dict(row["odds"])
                record["handicap"] = row.get("handicap")
                record["odds_at"] = row["quote_at"]
            for code, pool in (row.get("lottery_pools") or {}).items():
                if pool.get("combo") and pool.get("prices"):
                    record.setdefault("lottery_pools", {}).setdefault(code, dict(pool, at=pool.get("at")))


def update_health(board, old, count, sources):
    failures = [str(v.get("message", "")) for v in sources.values() if not v.get("ok") and v.get("status")!="waiting"]
    waiting = any(v.get("status")=="waiting" for v in sources.values())
    message = " ".join(failures).lower()
    status = "等待赛果" if waiting else "正常"
    if failures:
        status = "异常"
        if any(x in message for x in ("429", "limit", "requests", "quota", "限流")):
            status = "限流"
        elif any(x in message for x in ("timeout", "timed out", "超时", "504", "408")):
            status = "超时"
    last = old.get("health", {}).get("last_success")
    if not old.get("health") and old.get("sources") and all(v.get("ok") for v in old["sources"].values()):
        last = old.get("beijing_now")
    board["health"] = {"status": status, "count": count,
                       "last_success": last if failures or (waiting and not any(v.get("ok") for v in sources.values())) else board["beijing_now"]}


def settle(history, ledger, key):
    # API-Football score/status alone is not official lottery settlement evidence.
    # Read only explicit authorized, immutable external official result records.
    from official_results import load_jc_results, confirmed_jc, provenance
    now=now_cst()
    records=load_jc_results(now)
    if not records:return 0
    anchors={}
    for track in ("draws","sale","primary","secondary","listed","comparison","comparison_revisions","search"):
        for row in history.get(track) or []:
            if row.get("api_fixture_id") and all(row.get(k) for k in ("match_no","home","away","kickoff")):
                fid=str(row["api_fixture_id"])
                anchors.setdefault(fid,[]).append(row)
    def resolve(row):
        result=confirmed_jc(row,records,now)
        if result:return result
        # Older paper legs may have a stable fixture and exact official match label,
        # but no kickoff. Recover identity only from an exact stored fixture record.
        fid=str(row.get("api_fixture_id",""))
        candidates=[]
        for anchor in anchors.get(fid,[]):
            if row.get("match_no")!=anchor.get("match_no"):continue
            label=f"{anchor['home']} VS {anchor['away']}"
            if row.get("label") and row["label"]!=label:continue
            if any(row.get(k) and row[k]!=anchor.get(k) for k in ("home","away","kickoff","cutoff","official_issue","issue")):continue
            if not (row.get("label")==label or (row.get("home")==anchor["home"] and row.get("away")==anchor["away"])):continue
            match=confirmed_jc(anchor,records,now)
            if match and match not in candidates:candidates.append(match)
        return candidates[0] if len(candidates)==1 else None
    verified=set()
    def apply(row,r,track):
        # Previously imported/unverified outcomes must not survive a verified correction.
        for field in ("result","score","half","void","hit","hit_dual","settled"):
            row.pop(field,None)
        row.update(provenance(r))
        verified.add(r["api_fixture_id"])
        if r["status"]=="void":
            row.update(void=True,settled=True,hit=None,hit_dual=None)
            return
        row.update(result=r["result"],score=r["score"],half=r.get("half"),settled=True)
        if track=="sale":
            row.update(hit=r["result"]==(row.get("single") or (row.get("pick") or [None])[0]),hit_dual=r["result"] in (row.get("dual") or []))
        elif track in ("primary","secondary","listed"):
            row.update(hit=r["result"] in (row.get("pick") or []),hit_dual=r["result"] in (row.get("dual") or row.get("pick") or []))
    for track in ("draws","sale","comparison","comparison_revisions","primary","secondary","listed"):
        for row in history.get(track) or []:
            if (row.get("settled") or row.get("result") or row.get("void")) and stored_jc_result_valid(row,now):continue
            r=resolve(row)
            if r:apply(row,r,track)
    for order in ledger.get("orders") or []:
        if order.get("status")!="待结算":continue
        legs=order.get("legs") or []
        if not legs or not all(valid_lock(l) for l in legs):continue
        found=[resolve(leg) for leg in legs]
        if not legs or not all(found):continue
        # Work with a copy so malformed payout does not partially mutate pending legs.
        candidate=dict(order,legs=[dict(leg,**provenance(r),result="void" if r["status"]=="void" else r["result"],score=r.get("score") or "") for leg,r in zip(legs,found)])
        payout=match_analysis.payout(candidate)
        if payout is None:continue
        order.update(candidate)
        order["status"]="退回" if all(l["result"]=="void" for l in order["legs"]) else "中奖" if payout else "未中"
        order["payout"]=payout
        order["profit"]=round(payout-order["stake"],2)
        ledger["balance"]=round(ledger.get("balance",0)+payout,2)
        ledger["payout"]=round(ledger.get("payout",0)+payout,2)
        verified.update(r["api_fixture_id"] for r in found)
    for row in history.get("parlays") or []:
        if row.get("settled") and stored_ticket_valid(row,now):continue
        ids=row.get("api_fixture_ids") or [];legs=row.get("legs") or [];picks=row.get("picks") or []
        if not ids or not len(ids)==len(legs)==len(picks) or not all(valid_lock(l) for l in legs):continue
        found=[resolve(dict(leg,api_fixture_id=fid)) for fid,leg in zip(ids,legs)]
        if not all(found):continue
        row.pop("void",None);row.pop("hit",None)
        row["official_confirmation"]=True
        row["official_results"]=[provenance(r)|{"api_fixture_id":r["api_fixture_id"]} for r in found]
        row["settled"]=True
        if any(r["status"]=="void" for r in found):row.update(void=True,hit=None)
        else:row["hit"]=all(r["result"] in pick for r,pick in zip(found,picks))
        verified.update(r["api_fixture_id"] for r in found)
    return len(verified)


def place_order(ledger, order):
    legs=order.get("legs") or []
    if not legs or any(not valid_lock(leg) for leg in legs) or len({leg["official_match_id"] for leg in legs})!=len(legs):return
    if len(legs)==1 and legs[0].get("single") is not True:return
    if len(legs)>1 and not all(leg.get("combo_allowed") is True for leg in legs):return
    order={**order,**META,"locked_at":max(leg["locked_at"] for leg in legs),"cutoff":min(leg["cutoff"] for leg in legs)}
    def signature(o):return sorted((x.get("official_match_id",""),tuple(sorted(x.get("pick") or []))) for x in o.get("legs",[]))
    if any(signature(x)==signature(order) for x in ledger.get("orders",[])):return
    if any(item.get("id") == order["id"] for item in ledger.get("orders") or []):
        return
    stake = STAKE * math.prod(len(l["pick"]) for l in order["legs"])
    if not stake or ledger.get("balance", 0) < stake:
        return
    ledger["balance"] = round(ledger["balance"] - stake, 2)
    ledger["invested"] = round(ledger.get("invested", 0) + stake, 2)
    order["stake"] = stake
    order["status"] = "待结算"
    order["payout"] = 0
    order["profit"] = 0
    order["time"] = iso(now_cst())
    ledger.setdefault("orders", []).insert(0, order)


def leg_from(match):
    return {**lock_meta(match,now_cst()),"single":match.get("single") is True,"combo_allowed":match.get("combo_allowed") is True,
        "match_no": match["match_no"],
        "label": f"{match['home']} VS {match['away']}",
        "home": match["home"], "away":match["away"], "kickoff":match.get("kickoff"), "cutoff":match.get("cutoff"),
        "api_fixture_id": match.get("api_fixture_id"),
        "pick": match["pick"],
        "odds": match["odds"],
    }


def backfill_dual_hits(history):
    for track in ("primary", "secondary"):
        for row in history.get(track) or []:
            if not row.get("settled"):
                continue
            result = row.get("result")
            if not result:
                continue
            pick = row.get("pick") or []
            dual = row.get("dual") or (pick if len(pick) > 1 else pick)
            if not row.get("dual") and len(pick) > 1:
                row["dual"] = list(pick)
            row["hit_dual"] = result in dual
            if len(pick) == 1:
                row["hit"] = result in pick


def stored_jc_result_valid(row,now=None):
    from official_results import normalized_jc
    return normalized_jc({**row,"issue":row.get("official_issue"),"status":"void" if row.get("void") or row.get("result")=="void" else "settled"},now or now_cst()) is not None


def safe_public_history_result(row):
    if not (row.get("result") or row.get("score") or row.get("void") or row.get("settled")) or stored_jc_result_valid(row):return dict(row)
    out=dict(row)
    for field in ("result","score","half","void","hit","hit_dual","official_confirmation","result_source","confirmed_at","settled_at"):
        out.pop(field,None)
    out["settled"]=False
    return out


def stored_ticket_valid(ticket,now=None):
    from official_results import when,official_url
    now=now or now_cst()
    legs=ticket.get("legs") or [];results=ticket.get("official_results") or []
    if not legs or not all(valid_lock(l) for l in legs) or ticket.get("official_confirmation") is not True or len(legs)!=len(results):return False
    ids=[str(r.get("api_fixture_id") or "") for r in results]
    if not all(ids) or len(set(ids))!=len(ids):return False
    for leg in legs:
        matches=[r for r in results if str(r.get("api_fixture_id"))==str(leg.get("api_fixture_id"))]
        if len(matches)!=1:return False
        r=matches[0];at=when(r.get("confirmed_at"));cut=when(leg.get("cutoff"),True);kick=when(leg.get("kickoff"),True)
        if r.get("official_confirmation") is not True or not r.get("official_issue") or not official_url(r.get("result_source"),"sporttery.cn"):return False
        if not all((at,cut,kick)) or not cut<=at<=now or (not ticket.get("void") and at<kick):return False
    return True


def safe_public_ticket(ticket):
    if not (ticket.get("settled") or ticket.get("void") or ticket.get("hit") is not None) or stored_ticket_valid(ticket):return dict(ticket)
    cleaned=dict(ticket,settled=False)
    for key in ("void","hit","official_confirmation","official_results","settled_at"):cleaned.pop(key,None)
    return cleaned


def history_public(history, ledger):
    history={**history,**{k:[safe_public_history_result(r) for r in history.get(k,[]) if valid_lock(r)] for k in ("primary","secondary","listed")}}
    ledger={**ledger,"orders":[r for r in ledger.get("orders",[]) if r.get("research_epoch")==META["research_epoch"] and all(valid_lock(l) for l in r.get("legs",[]))]}
    backfill_dual_hits(history)
    parlay_rows = [safe_public_ticket(r) for r in history.get("parlays",[]) if r.get("research_epoch")==META["research_epoch"] and r.get("legs") and all(valid_lock(l) for l in r["legs"])]
    parlay_settled = [row for row in parlay_rows if row.get("settled") and not row.get("void")]
    return {
        "history": {
            "primary": batch_stats(history.get("primary") or []),
            "primary_dual": batch_stats(history.get("primary") or [], 10, "hit_dual"),
            "secondary": batch_stats(history.get("secondary") or []),
            "secondary_dual": batch_stats(history.get("secondary") or [], 10, "hit_dual"),
            "parlay": {
                "settled": len(parlay_settled),
                "hits": sum(1 for row in parlay_settled if row.get("hit")),
                "rate": round(sum(1 for row in parlay_settled if row.get("hit")) / len(parlay_settled) * 100, 1) if parlay_settled else None,
            },
            "listed": list(reversed(history.get("listed") or ((history.get("primary") or []) + (history.get("secondary") or [])))),
            "parlays": list(reversed(parlay_rows)),
            "recent": list(reversed((history.get("primary") or []) + (history.get("secondary") or [])))[:30],
        },
        "ledger": {
            **META, "initial": ledger.get("initial", 1000),
            "balance": round(ledger.get("balance", 1000), 2),
            "invested": round(ledger.get("invested", 0), 2),
            "payout": round(ledger.get("payout", 0), 2),
            "profit": round(ledger.get("payout", 0) - ledger.get("invested", 0), 2),
            "orders": ledger.get("orders") or [],
        },
    }


def update_daily_poster(history, board_doc):
    """Cache one completed review per issue date, retaining only five Beijing dates."""
    today = now_cst().date()
    cutoff = (today - timedelta(days=4)).isoformat()
    end = today.isoformat()
    history.pop("daily_poster", None)  # replace the old single-poster format
    history["daily_posters"] = {
        day: poster for day, poster in (history.get("daily_posters") or {}).items()
        if cutoff <= day <= end
    }
    if not history.get("draws") and not history.get("sale"):
        return
    theme = ["amber", "lime", "crimson"][board_doc.get("scan_number", 0) % 3]
    try:
        run = subprocess.run(
            ["node", str(ROOT / "daily-review.js"), end, theme], input=json.dumps(history, ensure_ascii=False),
            stdout=subprocess.PIPE, encoding="utf-8", check=True, timeout=20,
        )
        history["daily_posters"] = json.loads(run.stdout)
        print("Daily review posters", len(history["daily_posters"]))
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        # Do not delay results or discard existing valid posters if rendering fails.
        print("Review poster deferred to browser", type(exc).__name__)


def settle_only():
    DATA.mkdir(exist_ok=True)
    key = (os.environ.get("API_FOOTBALL_KEY") or "").strip()
    history = load("history.json", {"primary": [], "secondary": [], "parlays": []})
    ledger = load("ledger.json", {"initial": 1000, "balance": 1000, "invested": 0, "payout": 0, "orders": []})
    board_doc = load("board.json", {})
    require_epoch(history,ledger,board_doc)
    previous = dict(board_doc)
    try:
        count = settle(history, ledger, key)
        source = {"ok": bool(count), "status": "updated" if count else "waiting",
                  "message": "已核验官方赛果" if count else "等待官方赛果核验或暂无新增"}
    except (ValueError, OSError) as exc:
        count = 0
        source = {"ok": False, "message": str(exc)}
    published = history_public(history, ledger)
    board_doc.update(published)
    board_doc["comparison"] = comparison.publish(history)
    board_doc["updated_at"] = iso(now_cst())
    board_doc["beijing_now"] = now_cst().strftime("%Y-%m-%d %H:%M")
    board_doc["sources"]={**board_doc.get("sources", {}), "results": source}
    shown=(previous.get("health") or {}).get("count") or previous.get("on_sale_count") or 0
    update_health(board_doc, previous, shown, board_doc["sources"])
    import build_search
    history["search"] = build_search.record_current(board_doc, history)
    board_doc["mixed_replay"] = mixed_replay.summarize(history,now_cst())
    board_doc["score_replay"] = score_replay.report(history, now_cst())
    board_doc["score_model_stats"]=score_model_stats.compute(history)
    board_doc["mixed_rates"] = mixed_replay.recommended_rates(history,now_cst())
    # Research-only readout. No historical locks, ledger changes or transaction.
    research_audit={}
    if os.environ.get("MATCHPREDICT_RESEARCH_AGGREGATES_AUTHORIZED")=="true":
        from paper_combo_store import read_private_aggregate
        research_audit=read_private_aggregate(os.environ.get("MATCHPREDICT_PRIVATE_JC_DB"))
    board_doc["paper_combo"] = paper_combo.report(board_doc,now_cst(),audit=research_audit)
    board_doc["api_prediction_check"] = api_predictions.report(history)
    validation.monitor(board_doc,history,_api,now_cst())
    board_doc["quota"].update(limit_reason=_api.get("limit_reason"),daily_reserved=_api.get("daily_reserve"),minute_remaining=_api.get("minute_remaining"),future_full_scans=_api.get("future_full_scans"),future_active_scans=_api.get("future_active_scans"))
    update_daily_poster(history, board_doc)
    snapshot=iso(now_cst())
    for doc in (history,ledger,board_doc):doc.update(META,snapshot_id=snapshot)
    save("history.json", history)
    save("ledger.json", ledger)
    save("board.json", board_doc)
    recent = published["history"]["recent"]
    pending = sum(1 for row in recent if not row.get("settled"))
    print(f"settle-only pending_recent={pending} beijing={board_doc['beijing_now']}")


def rank_qualified(rows, now):
    """Rank every already-qualified fresh research record; no list quota."""
    return sorted((item for item in rows if item.get("qualified") and forecast_ready(item,now)), key=lambda item:-item["confidence"])


def main():
    reset_budget()
    DATA.mkdir(exist_ok=True)
    if os.environ.get("SETTLE_ONLY", "").lower() in ("1", "true", "yes"):
        settle_only()
        return
    key = (os.environ.get("API_FOOTBALL_KEY") or "").strip()
    # Quote freshness is 15 minutes. A cached sale list cannot stay current
    # across the half-hour scan, so every scan rereads the open list.
    force_lottery = True
    history = load("history.json", {"primary": [], "secondary": [], "parlays": []})
    ledger = load("ledger.json", {"initial": 1000, "balance": 1000, "invested": 0, "payout": 0, "orders": []})
    previous_board = load("board.json", {})
    require_epoch(history,ledger,previous_board)
    if now_cst()<START:
        print("V150: 未到研究周期，停止扫描，不产生新记录。")
        return
    odds_state = load("odds_state.json", {})
    geo_cache = load("geo_cache.json", {})
    table_cache = {}
    squad_cache = {}
    recent_cache = {}
    book = RatingBook(key) if key else None
    sources = {"lottery": {}, "api_football": {"ok": False, "message": "未配置 API_FOOTBALL_KEY"}, "weather": {"ok": False, "message": "未请求"}}
    try:
        lottery, sources["lottery"] = fetch_lottery(force=force_lottery)
    except Exception as exc:
        cached = load("lottery_cache.json", {}).get("matches") or []
        lottery = cached
        sources["lottery"] = {"ok": False, "message": f"体彩名单读取失败：{exc}", "count": len(cached), "cached": bool(cached)}
    published_schedule=[]
    raw_pools = goals.fetch_pools(http_get, use_system_certs=True, schedule_out=published_schedule)
    pool,pools=verified_open_rows(lottery,raw_pools,sources["lottery"],now_cst())
    # Official pages open match by match. A reachable quoted row can enter now;
    # ranking still uses the existing score and does not wait for the official board.
    reachable=reachable_open_rows(lottery,sources["lottery"],now_cst())
    if reachable:
        pool=merge_open_rows(pool,reachable)
    # Official pages can return one market and miss another. Fill every opened
    # market that is still absent, instead of stopping after the first pool.
    if lottery and any(not pools.get(code) for code in ("had","hhad","ttg","crs")):
        fallback=goals.fetch_reachable_pools(http_get,lottery)
        for code in ("had","hhad","ttg","crs"):
            if not pools.get(code) and fallback.get(code):
                pools[code]=fallback[code]
    if not pool:sources["lottery"]={**sources["lottery"],"active_verified":0,"message":str(sources["lottery"].get("message",""))+" · 当前没有已开售且有报价的场次"}
    else:sources["lottery"]={**sources["lottery"],"active_verified":len(pool),"message":str(sources["lottery"].get("message",""))+f" · 已加入 {len(pool)} 场"}
    lottery=pool
    fixtures = []
    api_errors = []
    if key and pool:
        dates = {(match.get("kickoff") or "")[:10] for match in pool if len(match.get("kickoff") or "") >= 10}
        dates = sorted(dates)
        try:
            fixtures, api_errors = fetch_fixtures(key, dates)
            sources["api_football"] = {
                "ok": not api_errors,
                "message": "赛程已读取" if not api_errors else "；".join(api_errors)[:240],
                "fixtures": len(fixtures),
            }
        except Exception as exc:
            sources["api_football"] = {"ok": False, "message": str(exc)[:240]}
    elif not key:
        sources["api_football"] = {"ok": False, "message": "仓库 Secret API_FOOTBALL_KEY 还没有配置，实力模型、伤停、首发和自动结算未运行"}
    else:
        sources["api_football"] = {"ok": False, "message": "当前没有已开售且有报价的场次，实力模型未运行"}

    prepared = []
    scored = []
    weather_ok = 0
    import external_quote_audit as quote_audit
    import api_market_adapter as api_market
    external_records=quote_audit.load_authorized()
    quote_reviews=[]
    audit_history=history.setdefault("external_quote_audits",[])
    audit_seen={(r.get("official_match_id"),r.get("quote_at"),r.get("status")) for r in audit_history if isinstance(r,dict)}
    audit_required=os.environ.get("MATCHPREDICT_EXTERNAL_ODDS_AUDIT_AUTHORIZED")=="true"
    previous_locks={p["api_fixture_id"]:p for p in history.get("comparison",[])+history.get("comparison_revisions",[]) if not p.get("void") and not p.get("result")}
    matches=[(m,choose_fixture(m,fixtures) if fixtures else None) for m in pool]
    schedule_at=now_cst()
    configure_model_budget([m for m,f in matches if f],schedule_at)
    matches.sort(key=lambda item:comparison.capture_priority(item[0],item[1],previous_locks,schedule_at))
    profile_session=comparison.capture_session()
    for match,fixture in matches:
        refusals_before=_api.get("refusals",0)
        audit,_comparison_books=quote_audit.evaluate(match,fixture,external_records,now_cst())
        verified_books=quote_audit.verified_external_books(match,fixture,external_records,now_cst())
        market_evidence=api_market.summarize((verified_books or {}).get("books",[]),"authorized-private-record-v1")
        # Independent direction is separate from optional official-price comparison.
        # The provider snapshot is time-validated, never manufactured from receipt time.
        if not verified_books and not audit_required and key and os.environ.get("MATCHPREDICT_PUBLIC_DATA_AUTHORIZED")=="true" and api_market.fixture_ok(match,fixture,now_cst(),alias_hits):
            try:
                payload=api_get(f"/odds?fixture={fixture['fixture']['id']}",key)
                verified_books,market_evidence=api_market.adapt(match,fixture,payload,now_cst(),alias_hits)
            except (OSError,ValueError,TypeError,KeyError):
                verified_books,market_evidence=None,None
        if market_evidence:audit={**audit,"market_direction":market_evidence}
        review={"official_match_id":match.get("official_match_id"),"match_no":match.get("match_no"),"kickoff":match.get("kickoff"),"quote_at":match.get("quote_at"),**audit}
        quote_reviews.append(review)
        audit_ident=(review["official_match_id"],review["quote_at"],review["status"])
        if all(audit_ident) and audit_ident not in audit_seen:
            audit_history.append({**META,**review});audit_seen.add(audit_ident)
        # External quote audit stays a record. It does not hold back a match
        # that already has a current sale quote, unless that audit was authorized.
        if audit_required and not quote_audit.ready(audit,now_cst()):continue
        market = devig(match["odds"])
        model = None
        injury_note = "未取到伤停"
        context_rest = ""
        lineup = "未公布"
        lineup_confirmed = False
        needs, ready, missing = {}, [], []
        weather = {"label": "—", "harsh": False}
        api_fixture_id = None
        home_id = away_id = None
        home_rate = away_rate = None
        lam_h = lam_a = None
        prematch = None
        if fixture:
            api_fixture_id = fixture["fixture"]["id"]
            home_id = fixture["teams"]["home"]["id"]
            away_id = fixture["teams"]["away"]["id"]
            venue = (fixture.get("fixture") or {}).get("venue") or {}
            try:
                found, _why = weather_for(venue.get("city") or "", match["kickoff"], geo_cache)
                if found:
                    weather = found
                    weather_ok += 1
            except Exception:
                weather = {"label": "天气暂不可用", "harsh": False}
            try:
                rated = book.rates(fixture, now_cst()) if book else None
                if rated:
                    home_rate = rated["home"]
                    away_rate = rated["away"]
                    lam_h, lam_a = rated["lam_h"], rated["lam_a"]
                    if weather.get("harsh"):
                        lam_h *= 0.94
                        lam_a *= 0.94
                    injury_payload = api_get(f"/injuries?fixture={api_fixture_id}", key)
                    missing = []
                    for item in injury_payload.get("response") or []:
                        player = item.get("player") or {}
                        team_id = (item.get("team") or {}).get("id")
                        if player.get("name"):
                            missing.append((team_id, player.get("id"), player.get("name")))
                    home_missing = [(pid, name) for team_id, pid, name in missing if team_id == home_id][:6]
                    away_missing = [(pid, name) for team_id, pid, name in missing if team_id == away_id][:6]
                    lam_h, home_notes = cut_roles(lam_h, home_missing, squad_roles(home_id, key, squad_cache))
                    lam_a, away_notes = cut_roles(lam_a, away_missing, squad_roles(away_id, key, squad_cache))
                    injury_note = ("伤停暂未核实" if injury_payload.get("errors") or injury_payload.get("_status",200)!=200
                           else "未收录明确伤停" if not missing else "有伤停，位置待核实")
                    if home_notes or away_notes:
                        injury_note = "缺阵 " + "；".join(
                            [f"主队 {'、'.join(home_notes)}" if home_notes else "", f"客队 {'、'.join(away_notes)}" if away_notes else ""]
                        ).strip("；")
                    try:
                        _adj, needs, _text = match_context(
                            league_table(fixture, key, table_cache), home_id, away_id, "", "", "主胜",
                        )
                    except Exception:
                        needs = {}
                    lam_h, lam_a, rest_note = rest_stars(lam_h, lam_a, needs)
                    if rest_note:
                        context_rest = rest_note
                    else:
                        context_rest = ""
                    prematch = prematch_adjust(book, fixture, home_id, away_id, match["kickoff"], key, recent_cache, lam_h, lam_a)
                    lam_h, lam_a = prematch["lam_h"], prematch["lam_a"]
                    model = score_matrix(lam_h, lam_a, rated["rho"])
                    lineups = api_get(f"/fixtures/lineups?fixture={api_fixture_id}", key)
                    ready = [item for item in (lineups.get("response") or []) if item.get("startXI")]
                    if len(ready) >= 2:
                        lineup = "已确认"
                        lineup_confirmed = True
                    else:
                        lineup = "未公布"
            except Exception as exc:
                injury_note = f"动态数据不完整：{exc}"[:80]
        if not fresh_sale(match,now_cst()):continue
        odds_key = f"{match['official_match_id']}|{match['kickoff']}|{match['match_no']}"
        previous_state = odds_state.get(odds_key) or {}
        current_odds = {"home": match["odds"]["home"], "draw": match["odds"]["draw"], "away": match["odds"]["away"], "ts": match["quote_at"]}
        def older(q):
            t=strict_time((q or {}).get("ts"));ct=strict_time(current_odds["ts"])
            return q if t and ct and START<=t<ct else current_odds
        opening=older(previous_state.get("opening"))
        previous=older(previous_state.get("current"))

        state = {"opening": opening, "previous": previous, "current": current_odds}
        odds_state[odds_key] = state
        odds_prev = None
        if previous_state.get("current"):
            odds_prev = {
                "home": previous_state["current"].get("home"),
                "draw": previous_state["current"].get("draw"),
                "away": previous_state["current"].get("away"),
            }
        book_odds = verified_books
        if audit_required and not quote_audit.ready(audit,now_cst()):continue
        model_points = to_points(model) if model else None
        market_points = to_points(market) if market else None
        baseline = blend_triple(model, market) if model and market else None
        baseline_pick = rank_triple(baseline)[:2] if baseline else []
        direction_market=comparison.external_market(book_odds)
        raw = dict(match, api_fixture_id=api_fixture_id, model_points=model_points, market_points=market_points, **({"external_quote_audit":audit} if audit_required else {}),
                   points=to_points(baseline) if baseline else {}, pick=baseline_pick, single_pick=baseline_pick[:1],
                   agree=bool(model and direction_market and rank_triple(model)[0]==rank_triple(direction_market)[0]),
                   started=bool(match.get("started") or match_started(match)), injury=injury_note, book_odds=book_odds, external_market_evidence=market_evidence,
                   _opening=opening, _lineups=ready, _needs=needs, _harsh=weather.get("harsh"),
                   _missing={side:[pid for tid,pid,name in missing if tid==team and pid]
                             for side,team in (("home",home_id),("away",away_id))})
        markets = None
        if model and prematch:
            markets = match_analysis.score_markets(lam_h,lam_a,rated["rho"],match.get("handicap"),tau)
            raw["_profiles"] = prematch.get("profiles")
            raw["analysis"] = match_analysis.diagnostic(markets,raw,prematch.get("form_signal"),prematch.get("hist_games",[]))
        raw["base_budget_interrupted"]=_api.get("refusals",0)>refusals_before
        prepared.append((raw,fixture,market,model,prematch,markets,home_id,away_id,home_rate,away_rate,
                         lam_h,lam_a,rated if model else None,context_rest,weather,lineup,lineup_confirmed,state,odds_prev))

        # Complete seven-dimensional inputs while the fixture's base input requests
        # are still in the same cache, before later fixtures spend the global cap.
        if key and fixture and raw.get("single_pick") and not raw["base_budget_interrupted"] and (not audit_required or quote_audit.ready(raw.get("external_quote_audit"),now_cst())):
            comparison.capture([raw],history,[fixture],now_cst(),
                               lambda path:api_get(path,key),now_cst,session=profile_session)
    locks = {p["api_fixture_id"]:p for p in (history.get("comparison",[])+history.get("comparison_revisions",[])) if not p.get("void") and not p.get("result")}
    # Optional PRIVATE observer refresh only after explicit lawful-data authorization.
    # Does not overwrite existing seven-dimensional capture or ranking.
    private_refresh = os.environ.get("MATCHPREDICT_PRIVATE_RESEARCH_AUTHORIZED")=="true"
    research_calls = 0
    pacecal_fits = {}
    research_deadline = time.monotonic()+60
    def get_research_profile(path):
        nonlocal research_calls
        if not private_refresh or not key or research_calls>=20 or time.monotonic()>research_deadline or _api.get("limited") or (_api.get("remaining") is not None and _api["remaining"]<750):
            return []
        research_calls+=1
        response=api_get(path,key)
        return response.get("response",[]) if not response.get("errors") else []
    for (match,fixture,market,model,prematch,markets,home_id,away_id,home_rate,away_rate,
         lam_h,lam_a,rated,context_rest,weather,lineup,lineup_confirmed,state,odds_prev) in prepared:
        if audit_required and not quote_audit.ready(match.get("external_quote_audit"),now_cst()):continue
        api_fixture_id, injury_note, book_odds = match["api_fixture_id"], match["injury"], match["book_odds"]
        model_points,market_points = match["model_points"],match["market_points"]
        signals = comparison.production(match,locks.get(api_fixture_id),(prematch or {}).get("profiles"),now_cst())
        # Separate fresh research probabilities, built only from coherent current inputs.
        # Without a verified profile or a refresh authorization, changed-input candidates are withheld.
        # Current forecast uses the actual versioned capture, not a stale lock paired to new prices.
        fresh_research={"available":False,"reason":"等待当前资料完整重算"}
        if signals:
            fresh_research={"available":True,"forecast_at":signals["at"],"profile_at":signals["at"],"input_revision":signals.get("research_input_revision"),"points":to_points(signals["new"]),"analysis":signals.get("analysis") or match.get("analysis") or {}, "profile_confirmed":all(p.get("confirmed") for p in signals.get("profiles",[]))}
        blended = signals.get("new")
        shown = to_points(blended) if blended else {"主胜":0,"平":0,"客胜":0}
        ranked = rank_triple(blended)[:2] if blended else []
        pick, single_pick = ranked, ranked[:1]
        single_name = ranked[0] if ranked else None
        single_rate = shown.get(single_name,0)
        dual_rate = sum(shown[k] for k in ranked)
        model_top = single_name
        external_market = comparison.external_market(book_odds)
        market_top = rank_triple(external_market)[0] if external_market else None
        agree = bool(single_name and single_name==market_top)
        move_text, _official_danger = move_label(LABEL_ODDS[single_name], state) if single_name else ("没有合成方向", False)
        # Official price changes are recorded, not used to determine direction or stability points.
        _danger = "报价分歧" in signals.get("tags", [])
        motive_adj, context = 0, "未取到赛事阶段和积分榜"
        if fixture and key and single_name:
            try:
                league = fixture.get("league") or {}
                table = league_table(fixture, key, table_cache)
                motive_adj, _needs, context = match_context(
                    table, home_id, away_id, league.get("name") or match.get("league") or "", league.get("round") or "", single_name,
                )
            except Exception:
                context = "积分榜暂时没取到，不判断必须赢或必须平"
        if home_rate and away_rate and lam_h is not None:
            context += (
                f"实力：主队进攻{home_rate['attack']:+.2f}、防守{home_rate['defense']:+.2f}，"
                f"客队进攻{away_rate['attack']:+.2f}、防守{away_rate['defense']:+.2f}。"
                f"主场优势{rated['home_adv']:.2f}。本场期望进球{lam_h:.2f}对{lam_a:.2f}。"
            )
        else:
            context += "这场联赛的完场还不够，进攻和防守没估出来。"
        if context_rest:
            context += context_rest
        form_adj = 0
        if prematch:
            elo_note, elo_adj = elo_compare(prematch, model_top)
            form_adj = max(-6, min(6, (prematch.get("grade_adj") or 0) + elo_adj))
            table = []
            if fixture and key:
                try:
                    table = league_table(fixture, key, table_cache)
                except Exception:
                    table = []
            context += strength_text(table, home_id, away_id, home_rate, away_rate, prematch)
            context += prematch.get("text") or ""
            context += elo_note
            context += f"首发：{'已确认' if lineup_confirmed else '未公布'}。伤停按门将、后卫、中场、前锋分开计。"
        strength = min(40, round(single_rate * 0.55))
        grade = max(0, min(100, strength + (15 if agree else 0) + motive_adj + (4 if lineup_confirmed else 0) + form_adj))
        confidence = grade
        reasons = []
        if not fixture:
            reasons.append("未匹配到 API-Football 场次")
        elif not model_points:
            reasons.append("数学模型样本不足，不能只用体彩赔率")
        elif not market_points:
            reasons.append("普通胜平负暂无报价，另看让球评估")
        elif not blended:
            reasons.append("七维赛前锁定未完成")
        elif not external_market:
            reasons.append("外部市场资料不足，不用体彩报价代替方向")
        elif not agree:
            reasons.append(f"七维看{model_top}，市场看{market_top}，第一方向相反，不进推荐")
        elif _danger:
            reasons.append("外部报价分歧，稳定性不足，不上榜")
        elif grade < 50:
            reasons.append(f"综合分 {grade}，未到 50")
        if weather.get("harsh"):
            reasons.append(f"天气偏不利（{weather.get('label')}），已下调两边进球率")
        qualified = bool(blended) and agree and not _danger and grade >= 50 and fresh_sale(match,now_cst()) and signals.get("version")==150
        if model_points and market_points and single_name:
            direction = (
                f"七维主胜{shown['主胜']} 平{shown['平']} 客胜{shown['客胜']}。"
                f"七维看{model_top}，外部市场看{market_top or '资料待补'}。"
                f"双选 {ranked[0]}或{ranked[1]}，胜率 {dual_rate}%。"
                f"单选 {single_name}，胜率 {single_rate}%。"
            )
        elif model_points and market_points:
            model_top_now = rank_triple(model)[0] if model else None
            direction = (
                f"模型主胜{model_points['主胜']} 平{model_points['平']} 客胜{model_points['客胜']}。"
                f"市场主胜{market_points['主胜']} 平{market_points['平']} 客胜{market_points['客胜']}。"
                f"模型看{model_top_now}，市场看{market_top}。七维赛前锁定未完成。"
            )
        elif model_points:
            direction = "普通胜平负暂无报价。"
        else:
            direction = "数学模型未算出，不用赔率单独定方向。"
        summary = (
            direction
            + (f"综合分 {grade}，上榜。" if qualified else "未通过上榜条件。")
            + "体彩在售时采用七维胜平负概率。"
            + f"{context}。"
            + "命中率等完场后每满 10 场再算。"
            + f"伤停：{injury_note}。天气：{weather.get('label')}。首发：{lineup}。"
        )
        scored.append({
            **{k: match[k] for k in ("match_no", "league", "home", "away", "handicap", "cutoff", "kickoff", "single", "odds")},
            **META,**{k:match.get(k) for k in ("sale_verified","quote_at","sale_source_at","official_match_id","combo_allowed")},
            "forecast_at": signals.get("at"), "forecast_version":signals.get("version"), "forecast_revision":signals.get("research_input_revision"),
            **({"external_quote_audit":match.get("external_quote_audit")} if match.get("external_quote_audit") else {}),
            "_needs": match["_needs"],
            "paper_observation": fresh_research,
            "seven": {k:signals[k] for k in ("tags","missing","gap","performance","at") if k in signals},
            "started": bool(match.get("started") or match_started(match)),
            "api_fixture_id": api_fixture_id,
            "points": shown,
            "pick": pick,
            "single_pick": single_pick,
            "single_rate": single_rate,
            "dual_rate": dual_rate,
            "context": context,
            "confidence": confidence,
            "lineup": lineup,
            "lineup_confirmed": lineup_confirmed,
            "injury": injury_note,
            "weather": weather.get("label") or "—",
            "move": move_text,
            "odds_prev": odds_prev,
            "book_odds": book_odds,
            "danger": _danger,
            "low_price": False,
            "agree": agree,
            "model_points": model_points,
            "market_points": market_points,
            "external_market_points": to_points(external_market) if external_market else None,
            "external_market_evidence": match.get("external_market_evidence"),
            "market_direction_source": "external_independent_devig_median_v2",
            "reason": summary,
            "blockers": reasons,
            "qualified": qualified,
            "primary_ok": qualified,
            "secondary_ok": False,
        })

        if model and prematch and signals:
            if blended:
                markets = match_analysis.score_markets(lam_h,lam_a,rated["rho"],match.get("handicap"),tau,outcome=blended)
            scored[-1]["analysis"] = match_analysis.diagnostic(markets,scored[-1],prematch.get("form_signal"),
                                                                prematch.get("hist_games",[]))
            # Only new score/total fields in test V149. Direction, handicap, score
            # grade and ranking remain the already-computed production values.
            new_score=pacecal_runtime.proposal(prematch,home_id,away_id,lam_h,lam_a,rated["rho"],
                                               match["kickoff"],now_cst(),tau,pacecal_fits)
            if new_score:
                scored[-1]["analysis"]=pacecal_runtime.apply(scored[-1]["analysis"],new_score)
                if fresh_research.get("available"):
                    fresh_research["analysis"]=pacecal_runtime.apply(fresh_research.get("analysis")or{},new_score)


    if weather_ok:
        sources["weather"] = {"ok": True, "message": f"已取 {weather_ok} 场开赛时段天气"}
    elif key:
        sources["weather"] = {"ok": False, "message": "没有可用的球场坐标或预报"}

    scored=[r for r in scored if fresh_sale(r,now_cst()) and (not audit_required or quote_audit.ready(r.get("external_quote_audit"),now_cst()))]
    quote_counts=Counter(r["status"] for r in quote_reviews)
    sources["external_quote_audit"]={"ok": (not audit_required) or (bool(quote_reviews) and quote_counts["comparable"]==len(quote_reviews)),
        "message":f"报价可比性核验：可比 {quote_counts['comparable']} 场，待核验 {quote_counts['pending']} 场，价格差异需核验 {quote_counts['review']} 场"}
    market_direction_count=sum(bool(r.get("market_direction")) for r in quote_reviews)
    sources["external_market_direction"]={"ok":market_direction_count>0,"count":market_direction_count,
        "message":f"独立外部市场：已核验 {market_direction_count} 场，待补 {len(quote_reviews)-market_direction_count} 场；与体彩报价可比性分开"}
    qualified_rows = rank_qualified(scored, now_cst())
    # All qualifying research observations are listed, with no fixed slots.
    primary = qualified_rows
    secondary = []
    chosen = {item["match_no"] for item in primary + secondary}
    board = []
    for item in sorted(scored, key=lambda row: -row["confidence"]):
        if item["match_no"] in chosen:
            continue
        item = dict(item)
        item["why_out"] = "；".join(item["blockers"]) or "缺少有效赛前锁定"
        board.append(item)

    carried = {"primary": [] if not scored else [], "secondary": [], "board": []}

    def public(item, extra=""):
        return {
            **META,**{k:item.get(k) for k in ("sale_verified","quote_at","sale_source_at","official_match_id","combo_allowed","forecast_at","forecast_version","forecast_revision","danger")},
            "match_no": item["match_no"], "league": item["league"], "home": item["home"], "away": item["away"],
            "kickoff": item["kickoff"], "cutoff": item["cutoff"], "handicap": item["handicap"],
            "points": item["points"], "pick": item["pick"], "single_pick": item.get("single_pick") or [],
            "single_rate": item.get("single_rate") or 0, "dual_rate": item.get("dual_rate") or 0,
            "context": item.get("context") or "", "confidence": item["confidence"],
            "model_points": item.get("model_points"), "market_points": item.get("market_points"), "external_market_points": item.get("external_market_points"), "market_direction_source": item.get("market_direction_source"), "seven":item.get("seven"),
            "research_needs": {k:v for k,v in (item.get("_needs") or {}).items() if k in ("home","away") and v in ("must_win","must_draw","doomed")},
            "paper_observation":item.get("paper_observation"),
            "odds": item["odds"], "weather": item["weather"], "lineup": item["lineup"],
            "injury": item["injury"], "move": item["move"], "low_price": item["low_price"],
            "odds_prev": item.get("odds_prev"), "book_odds": None,
            "external_market_evidence": item.get("external_market_evidence"),
            **({"external_quote_audit":item.get("external_quote_audit")} if isinstance(item.get("external_quote_audit"),dict) else {}),
            "analysis": item.get("analysis"), "lineup_confirmed": item.get("lineup_confirmed",False),
            "qualified": bool(item.get("qualified")),
            "reason": item["reason"], "why_out": extra or item.get("why_out") or "",
            "single": item["single"], "api_fixture_id": item.get("api_fixture_id"),
            "started": bool(item.get("started") or match_started(item)),
        }

    def combo_groups(rows, size):
        if len(rows) < size:
            return []
        groups = []

        def walk(start, chosen):
            if len(chosen) == size:
                groups.append(list(chosen))
                return
            for index in range(start, len(rows)):
                chosen.append(rows[index])
                walk(index + 1, chosen)
                chosen.pop()

        walk(0, [])

        def avg(group):
            return sum(item.get("confidence") or 0 for item in group) / len(group)

        def chance(group):
            prod = 1.0
            for item in group:
                prod *= (item.get("single_rate") or 0) / 100
            return prod

        groups.sort(key=lambda group: (-chance(group), -avg(group)))
        return groups[:6]

    def combo(size):
        source = [item for item in primary+secondary if item.get("combo_allowed") is True and forecast_ready(item,now_cst())]
        if len(source) < size:
            return None
        legs = source[:size]
        price = 1.0
        for leg in legs:
            names = leg.get("single_pick") or leg["pick"][:1]
            shortest = min(leg["odds"].get(LABEL_ODDS[name]) or 99 for name in names)
            price *= shortest if shortest < 90 else 1
        return {
            "size": size,
            "confidence": round(sum(leg["confidence"] for leg in legs) / size),
            "odds": round(price, 2),
            "legs": [public(leg) for leg in legs],
        }

    singles = [public(item) for item in scored if item["single"] and forecast_ready(item,now_cst())]
    record_day = now_cst().strftime("%Y-%m-%d")
    record_draws(history, scored)
    match_analysis.record(history, [r for r in scored if forecast_ready(r,now_cst())], now_cst())
    record_sale(history, [r for r in scored if not match_started(r)], record_day)
    for item in primary:
        if not forecast_ready(item,now_cst()):continue
        remember(history, "primary", {**lock_meta(item,now_cst()),
            "id": f"{item['kickoff'][:10]}-{item['match_no']}",
            "date": now_cst().strftime("%Y-%m-%d"),
            "track": "主推", "match_no": item["match_no"], "home": item["home"], "away": item["away"],
            "kickoff": item["kickoff"], "pick": item.get("single_pick") or item["pick"][:1],
            "dual": item["pick"], "confidence": item["confidence"],
            "single_rate": item.get("single_rate") or 0,
            "api_fixture_id": item.get("api_fixture_id"),
            "settled": False, "hit": None, "score": "",
        })
        remember_day(history, {**lock_meta(item,now_cst()),
            "id": f"{record_day}-{item['match_no']}",
            "date": record_day,
            "track": "主推", "match_no": item["match_no"], "home": item["home"], "away": item["away"],
            "kickoff": item["kickoff"], "pick": item.get("single_pick") or item["pick"][:1],
            "dual": item["pick"], "confidence": item["confidence"],
            "single_rate": item.get("single_rate") or 0,
            "api_fixture_id": item.get("api_fixture_id"),
            "settled": False, "hit": None, "score": "",
        })
        placed = dict(item)
        placed["pick"] = item.get("single_pick") or item["pick"][:1]
        place_order(ledger, {
            "id": f"primary-{item['kickoff'][:10]}-{item['match_no']}",
            "type": "首推单场",
            "label": f"{item['match_no']} {item['home']} VS {item['away']} 单选{'/'.join(placed['pick'])} 双选{'/'.join(item['pick'])}",
            "legs": [leg_from(placed)],
        })
    for item in secondary:
        if not forecast_ready(item,now_cst()):continue
        remember(history, "secondary", {**lock_meta(item,now_cst()),
            "id": f"{item['kickoff'][:10]}-{item['match_no']}",
            "date": now_cst().strftime("%Y-%m-%d"),
            "track": "副推", "match_no": item["match_no"], "home": item["home"], "away": item["away"],
            "kickoff": item["kickoff"], "pick": item.get("single_pick") or item["pick"][:1],
            "dual": item["pick"], "confidence": item["confidence"],
            "single_rate": item.get("single_rate") or 0,
            "api_fixture_id": item.get("api_fixture_id"),
            "settled": False, "hit": None, "score": "",
        })
        remember_day(history, {**lock_meta(item,now_cst()),
            "id": f"{record_day}-{item['match_no']}",
            "date": record_day,
            "track": "副推", "match_no": item["match_no"], "home": item["home"], "away": item["away"],
            "kickoff": item["kickoff"], "pick": item.get("single_pick") or item["pick"][:1],
            "dual": item["pick"], "confidence": item["confidence"],
            "single_rate": item.get("single_rate") or 0,
            "api_fixture_id": item.get("api_fixture_id"),
            "settled": False, "hit": None, "score": "",
        })
    listed_now = [item for item in primary + secondary if item.get("combo_allowed") is True and forecast_ready(item,now_cst())]
    listed_now = sorted(listed_now, key=lambda item: -(item.get("confidence") or 0))
    for size, kind in ((2, "2串1"), (3, "3串1"), (4, "4串1")):
        for legs in combo_groups(listed_now, size):
            ticket_picks = []
            for leg in legs:
                single = leg.get("single_pick") or leg["pick"][:1]
                if (leg.get("single_rate") or 0) >= 60:
                    ticket_picks.append(list(single))
                else:
                    ticket_picks.append(list(leg.get("pick") or single))
            ordered = sorted(legs, key=lambda leg: leg.get("kickoff") or "")
            remember(history, "parlays", {
                "id": f"{record_day}-{kind}-" + "-".join(leg["match_no"] for leg in ordered),
                "date": record_day,
                "kind": kind,
                "api_fixture_ids": [leg.get("api_fixture_id") for leg in ordered],
                "picks": [ticket_picks[legs.index(leg)] for leg in ordered],
                "legs": [{**lock_meta(leg,now_cst()),"match_no": leg["match_no"], "home": leg["home"], "away": leg["away"], "kickoff": leg["kickoff"], "pick": ticket_picks[legs.index(leg)]} for leg in ordered],
                "settled": False, "hit": None,
            })
    two = combo(2)
    if two and len(listed_now) >= 2:
        legs = listed_now[:2]
        singles_only = []
        for leg in legs:
            copied = dict(leg)
            copied["pick"] = leg.get("single_pick") or leg["pick"][:1]
            singles_only.append(copied)
        place_order(ledger, {
            "id": "order-parlay2-" + "-".join(f"{leg['kickoff'][:10]}-{leg['match_no']}" for leg in legs),
            "type": "2串1",
            "label": " + ".join(f"{leg['match_no']} {'/'.join(leg['pick'])}" for leg in singles_only),
            "legs": [leg_from(leg) for leg in singles_only],
        })
    for item in scored:
        if not item["single"] or not item.get("qualified") or not item.get("api_fixture_id") or item.get("started"):
            continue
        placed = dict(item)
        placed["pick"] = item.get("single_pick") or item["pick"][:1]
        place_order(ledger, {
            "id": f"single-{item['kickoff'][:10]}-{item['match_no']}",
            "type": "体彩单场",
            "label": f"{item['match_no']} {item['home']} VS {item['away']} {'/'.join(placed['pick'])}",
            "legs": [leg_from(placed)],
        })
    result_source = {"ok": False, "status": "waiting", "message": "等待官方赛果核验"}
    if key:
        try:
            verified=settle(history, ledger, key)
            result_source={"ok": bool(verified), "status": "updated" if verified else "waiting",
                           "message": "已核验官方赛果" if verified else "等待官方赛果核验"}
        except Exception as exc:
            result_source = {"ok": False, "message": str(exc)}
            print("settlement incomplete", type(exc).__name__)

    published = history_public(history, ledger)
    board_doc = {
        **META, "scan_number": previous_board.get("scan_number", 0) + 1,
        "ok": True,
        "updated_at": iso(now_cst()),
        "beijing_now": now_cst().strftime("%Y-%m-%d %H:%M"),
        "on_sale_count": len(pool),
        "listed_count": len(primary)+len(secondary),
        "sale_dates": sorted({r["issue_date"][5:7]+"月"+r["issue_date"][8:]+"日" for r in published_schedule}),
        "published_schedule":published_schedule,
        "external_quote_audits":quote_reviews,
        "sources": sources,
        "primary": [public(item) for item in primary] + carried["primary"],
        "secondary": [public(item, "；".join(item["blockers"])) for item in secondary] + carried["secondary"],
        "combos": {"2": combo(2), "3": combo(3), "4": combo(4)},
        "singles": singles,
        "board": [public(item) for item in board] + carried["board"],
        "comparison": comparison.publish(history),
        **published,
        "note": "个人自用分析与虚拟资金复盘。页面不发起真实交易。",
    }
    if lottery or any(pools.get(code) for code in ("ttg", "crs", "had", "hhad")):
        goals.publish(board_doc,pools)
        current_forecasts={mixed_replay.key(r):r for group in ("primary","secondary","board") for r in board_doc[group] if forecast_ready(r,now_cst())}
        board_doc["goal_fixtures"]=goals.keep_estimates(board_doc.get("goal_fixtures",[]), current_forecasts, now_cst())
        if not sources["lottery"].get("cached"):
            current = {mixed_replay.key(r): r for group in ("primary", "secondary", "board")
                       for r in board_doc[group] if not r.get("started") and not match_started(r)}
            for draw in history.get("draws", []):
                row = current.get(mixed_replay.key(draw))
                if not row or draw.get("result") or draw.get("void"):
                    continue
                if row.get("pick"):
                    draw.setdefault("draw_warning", bool((row.get("analysis") or {}).get("draw_alert")
                        or "防平" in (row.get("seven") or {}).get("tags", [])
                        or "平" in row["pick"] or row["points"].get("平", 0) >= 25))
                if row.get("line_fallback", {}).get("ranked"):
                    draw.setdefault("listed_line", dict(row["line_fallback"], at=iso(now_cst())))
            capture_slip_prices(history, board_doc, now_cst())
            mixed_replay.capture(board_doc,history,now_cst())
            validation.lock_markets(history,board_doc,now_cst())
            score_replay.lock(history, board_doc, pools, now_cst())
    update_health(board_doc, previous_board, len(scored), {**sources, "results": result_source})
    import build_search
    history["search"] = build_search.record_current(board_doc, history)
    if lottery: mixed_replay.lock_recommendations(board_doc,history,now_cst())
    board_doc["mixed_replay"] = mixed_replay.summarize(history,now_cst())
    board_doc["score_replay"] = score_replay.report(history, now_cst())
    board_doc["score_model_stats"]=score_model_stats.compute(history)
    board_doc["mixed_rates"] = mixed_replay.recommended_rates(history,now_cst())
    # Research-only readout. No historical locks, ledger changes or transaction.
    research_audit={}
    if os.environ.get("MATCHPREDICT_RESEARCH_AGGREGATES_AUTHORIZED")=="true":
        from paper_combo_store import read_private_aggregate
        research_audit=read_private_aggregate(os.environ.get("MATCHPREDICT_PRIVATE_JC_DB"))
    board_doc["paper_combo"] = paper_combo.report(board_doc,now_cst(),audit=research_audit)
    # Shadow comparison only: no values feed into ranking, selection or the ledger.
    shadow = {"attempted": 0, "captured": 0, "eligible": 0}
    if key and sources["lottery"].get("ok") and not sources["lottery"].get("cached"):
        shadow = api_predictions.capture(history, [r for r in scored if forecast_ready(r,now_cst())], api_get, key, now_cst,
            can_request=lambda: not _api["limited"]
                and (_api["remaining"] is not None and _api["remaining"] > _api.get("daily_reserve",350)))
    board_doc["api_prediction_check"] = {**api_predictions.report(history), **shadow}
    print("API predictions shadow:", shadow)
    validation.monitor(board_doc,history,_api,now_cst())
    board_doc["quota"].update(limit_reason=_api.get("limit_reason"),daily_reserved=_api.get("daily_reserve"),minute_remaining=_api.get("minute_remaining"),future_full_scans=_api.get("future_full_scans"),future_active_scans=_api.get("future_active_scans"))
    update_daily_poster(history, board_doc)
    kept=("primary","secondary","board","goal_fixtures","published_schedule","sale_dates","combos","singles","mixed_recommendations","on_sale_count","listed_count")
    previous_open=any(isinstance(row,dict) and row.get("sale_verified") is True and row.get("official_match_id") for key in ("primary","secondary","board","goal_fixtures") for row in previous_board.get(key,[]))
    current_open=any(board_doc.get(key) for key in ("primary","secondary","board","goal_fixtures"))
    previous_listed=bool(previous_board.get("listed_count") or previous_board.get("primary") or previous_board.get("board"))
    current_listed=bool(board_doc.get("listed_count") or board_doc.get("primary") or board_doc.get("board"))
    scan_incomplete=(not sources["lottery"].get("ok")) or (not key) or (not sources["api_football"].get("ok"))
    if previous_open and ((not sources["lottery"].get("ok") and not current_open) or (scan_incomplete and previous_listed and not current_listed)):
        for key_name in kept:
            if key_name in previous_board:
                board_doc[key_name]=previous_board[key_name]
        board_doc["ok"]=False
        print("incomplete scan; kept the previous match board")
    snapshot=iso(now_cst())
    for doc in (history,ledger,board_doc):doc.update(META,snapshot_id=snapshot)
    save("history.json", history)
    save("ledger.json", ledger)
    save("board.json", board_doc)
    save("odds_state.json", odds_state)
    if book:
        book.save()
    print(f"board matches={len(scored)} primary={len(primary)} secondary={len(secondary)} api={sources['api_football']['message']}")


if __name__ == "__main__":
    main()
