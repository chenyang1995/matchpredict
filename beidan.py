"""Independent Beijing single-match research archive and paper simulations.
Official source: public XML used by Beijing Sports Lottery's data pages.
Never writes any existing 竞彩足球 file. No transaction features.
"""
from __future__ import annotations
import json, math, os, re, time, urllib.request
from pathlib import Path
from datetime import datetime,timedelta,timezone
from decimal import Decimal, ROUND_HALF_EVEN
from xml.etree import ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
import pipeline
from official_results import EPOCH,EPOCH_START,active_epoch,north_market_result

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"/"beidan"
CST=timezone(timedelta(hours=8))
SITE="https://www.bjlot.com.cn"
PAGE=SITE+"/ssm/dc200_spf.shtml"
INDEX=SITE+"/ssm/200/html/gameinfo_his.txt"
MARKETS={200:"handicap",230:"goals",250:"score",210:"odd_even",240:"half_full"}
SCORES=["1:0","2:0","2:1","3:0","3:1","3:2","4:0","4:1","4:2","胜其它","0:0","1:1","2:2","3:3","平其它","0:1","0:2","1:2","0:3","1:3","2:3","0:4","1:4","2:4","负其它"]
OPTIONS={"handicap":["3","1","0"],"goals":[str(x) for x in range(7)]+["7+"],"score":SCORES,"odd_even":["上单","上双","下单","下双"],"half_full":["3-3","3-1","3-0","1-3","1-1","1-0","0-3","0-1","0-0"]}
VOID_WORDS=("取消","无效","退票","作废")
BASE=Decimal("100")
MODEL_VERSION="bd-dc20-sp80-v1"

def dt(value):
    try:
        v=datetime.fromisoformat(value)
        return v.replace(tzinfo=CST) if v.tzinfo is None else v.astimezone(CST)
    except (ValueError,TypeError):return None

def stamp(now):return now.astimezone(CST).isoformat(timespec="seconds")
def read(path,default):
    try:return json.loads(path.read_text(encoding="utf-8"))
    except (OSError,ValueError):return default

def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(value,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    temp.replace(path)

def fetch(url):
    sep="&" if "?" in url else "?"
    req=urllib.request.Request(url+sep+"dt="+str(int(time.time()*1000)),headers={"User-Agent":"Mozilla/5.0","Referer":PAGE,"Cache-Control":"no-cache"})
    with urllib.request.urlopen(req,timeout=25) as r:
        body=r.read(8*1024*1024+1)
        if len(body)>8*1024*1024:raise ValueError("oversize source")
        return body

def xml_url(issue,game):return f"{SITE}/data/{game}ParlayGetGame_{issue}.xml"
def number(v):
    try:
        n=Decimal(str(v))
        return n if n.is_finite() else None
    except Exception:return None

def score_pair(s):
    if not re.fullmatch(r"\d{1,2}:\d{1,2}",s or ""):return None
    return tuple(map(int,s.split(":")))

def direction(a,b):return "3" if a>b else "1" if a==b else "0"
def score_category(h,a):
    s=f"{h}:{a}"
    return s if s in SCORES else {"3":"胜其它","1":"平其它","0":"负其它"}[direction(h,a)]
def result_for(market,score,line,half=None):
    if not score:return None
    h,a=score; total=h+a
    if market=="handicap":return direction(h+line,a)
    if market=="goals":return str(total) if total<7 else "7+"
    if market=="score":return score_category(h,a)
    if market=="odd_even":return ("上" if total>=3 else "下")+("单" if total%2 else "双")
    if market=="half_full" and half:return direction(*half)+"-"+direction(h,a)
    return None

def parse_market(body,issue,game,now):
    if b"<!DOCTYPE" in body.upper():raise ValueError("unexpected XML declaration")
    root=ET.fromstring(body)
    market=MARKETS[game]
    if root.findtext("code")!="0" or root.findtext("gameinfos/thisDraw/no")!=issue or root.findtext("gameinfos/id")!=str(game):
        raise ValueError("official source identity mismatch")
    names=[x.text for x in root.findall("gameinfos/selectionNames/item")]
    if names!=OPTIONS[market]:raise ValueError(f"market options changed: {market}")
    out={}
    for group in root.findall("./matches/matchInfo")+root.findall("./matchesp/matchInfo"):
        day=group.find("matchTime")
        date=day.get("time") if day is not None else ""
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",date or ""):raise ValueError("issue date missing")
        for x in group.findall("matchelem/item"):
            no=x.findtext("no");uid=x.findtext("matchupUniqueNo")
            if not (no and no.isdigit() and uid and uid.startswith(issue+"-")):raise ValueError("bad match key")
            if uid in out:raise ValueError("duplicate match")
            if x.findtext("gameTypeName") not in ("足球",None,""):continue
            try:line=int(x.findtext("handicap") or "0")
            except ValueError:continue
            cutoff=dt(x.findtext("endTime"))
            if not cutoff:continue
            home=x.findtext("host");away=x.findtext("guest")
            if not home or not away:continue
            state=x.findtext("matchandstate") or ""
            stop=x.findtext("matchstopstate") or ""
            drawed=x.findtext("drawed")=="True"
            raw_score=score_pair(x.findtext("soccer"))
            half=score_pair(x.findtext("halfsoccer"))
            sp={};display_sp={}
            for n,label in enumerate(names,1):
                v=number(x.findtext(f"spitem/sp{n}_v") or x.findtext(f"spitem/sp{n}"))
                if v is not None and v!=0:
                    sp[label]=v
                    shown=number(x.findtext(f"spitem/sp{n}"))
                    if shown is not None and shown!=0:display_sp[label]=str(abs(shown))
            is_void=now>=cutoff and (state in VOID_WORDS or stop in VOID_WORDS or (drawed and state=="已开奖" and raw_score is None and len(sp)==len(names) and all(v==Decimal("-1") for v in sp.values())))
            actual=result_for(market,raw_score,line,half)
            winners=[k for k,v in sp.items() if v<0]
            settled=now>=cutoff and drawed and state=="已开奖" and actual is not None and winners==[actual] and not is_void
            # Official summary can disagree with row. Require the signed winning SP AND matching score.
            if is_void: status="void"
            elif settled: status="settled"
            elif state=="销售中" and cutoff>now and not drawed:status="selling"
            elif cutoff>now and state in ("待开售","未开售"):status="scheduled"
            else:status="pending"
            market_row={"status":status,"ref_sp":{k:float(v) for k,v in sp.items() if v>0} if status=="selling" else {},
                        "winning":actual if settled else None,"draw_sp":str(abs(sp[actual])) if settled else None,
                        "display_draw_sp":display_sp.get(actual) if settled else None,
                        "display_ref_sp":{k:v for k,v in display_sp.items() if sp.get(k,0)>0} if status=="selling" else {},
                        "source":xml_url(issue,game),"fixture_id":uid,"issue":issue,"market":market,
                        "official_confirmation":status in ("settled","void"),"confirmed_at":stamp(now) if status in ("settled","void") else None,
                        "observed_at":stamp(now),"preclose_sp":{k:str(v) for k,v in sp.items() if v>0} if status=="selling" else {}}
            out[uid]={"id":uid,"issue":issue,"no":int(no),"date":date,"cutoff":stamp(cutoff),
                      "league":x.findtext("leagueName") or "","home":home,"away":away,"line":line,
                      "status":status,"score":x.findtext("soccer") if settled else None,
                      "half":x.findtext("halfsoccer") if settled else None,"market":market_row}
    return out

def merge_issue(sources,issue,now,previous):
    merged={}
    for game in sorted(sources):
        body=sources[game]
        rows=parse_market(body,issue,game,now)
        for uid,r in rows.items():
            old=merged.get(uid)
            if old and any(old[k]!=r[k] for k in ("issue","no","home","away","date","cutoff")):
                raise ValueError("official markets disagree on match identity")
            if not old:
                if game!=200:raise ValueError("match not in direction source")
                old={k:v for k,v in r.items() if k not in ("market","status","score","half")}
                old.update(markets={},score=None,half=None)
                merged[uid]=old
            if r["score"]:
                if old["score"] and old["score"]!=r["score"]:raise ValueError("official market result mismatch")
                old["score"]=r["score"];old["half"]=r["half"]
            old["markets"][MARKETS[game]]=r["market"]
    for uid,r in merged.items():
        old=previous.get(uid,{})
        # Never downgrade official results or mix game IDs, and retain previous official details.
        if old:
            if any(old.get(k)!=r.get(k) for k in ("issue","no","home","away","line","date","cutoff")):
                raise ValueError("official fixture identity changed; review required")
            if old.get("score") and r.get("score") and old["score"]!=r["score"]:
                raise ValueError("official settled score changed; review required")
            r["score"]=r.get("score") or old.get("score");r["half"]=r.get("half") or old.get("half")
            for k,m in old.get("markets",{}).items():
                if k not in r["markets"] or (m.get("status") in ("settled","void") and m.get("official_confirmation") is True):
                    if k in r["markets"] and r["markets"][k].get("status")=="settled" and m.get("status")=="settled" and r["markets"][k].get("draw_sp")!=m.get("draw_sp"):raise ValueError("official SP revised; review required")
                    # Preserve original locked value while allowing additional official display metadata.
                    r["markets"][k]=(r["markets"].get(k,{})|{a:b for a,b in m.items() if b is not None})
        states=[r["markets"].get(k,{}).get("status") for k in MARKETS.values()]
        r["status"]="settled" if all(s=="settled" or s=="void" for s in states) and r.get("score") else "void" if all(s=="void" for s in states) else "selling" if "selling" in states and dt(r["cutoff"])>now else "scheduled" if "scheduled" in states and dt(r["cutoff"])>now else "pending"
    return merged

def devig(sp,options):
    if any(number(sp.get(k)) is None or number(sp.get(k))<=0 for k in options):return None
    inv={k:1/float(sp[k]) for k in options};total=sum(inv.values())
    return {k:v/total for k,v in inv.items()}

def model_distributions(lh,la,rho,line):
    out={k:{x:0.0 for x in OPTIONS[k]} for k in ("handicap","goals","score","odd_even")}
    mass=0.0
    for h in range(24):
        for a in range(24):
            w=pipeline.poisson(h,lh)*pipeline.poisson(a,la)*max(.01,pipeline.tau(h,a,lh,la,rho))
            mass+=w
            for k in out:out[k][result_for(k,(h,a),line)]+=w
    return {k:{s:v/mass for s,v in d.items()} for k,d in out.items()}

def official_history_rates(row,fixtures,now):
    cutoff=dt(row["cutoff"])
    # Only official results with a real prior issue time; no future information or same-day post-result leaks.
    samples=[]
    for v in fixtures.values():
        when=dt(v.get("cutoff"))
        if v["league"]!=row["league"] or not when or when>=now-timedelta(hours=3) or when>=cutoff-timedelta(hours=3) or v.get("status")!="settled":continue
        result=score_pair(v.get("score"))
        if result and v["home"]!=v["away"]:samples.append((v["home"],v["away"],*result,when))
    if len(samples)<40:return None
    return pipeline.lambdas_from_fit(pipeline.fit_dixon_coles(samples,now),row["home"],row["away"])

class NorthAPI:
    """Read-only shared football cache, own limited API budget, no key written to disk."""
    def __init__(self,key,history,now):
        self.key=key
        self.history=history
        self.now=now
        self.calls=0
        self.limit=30
        self.daily_limit=300
        self.usage=history.setdefault("api_usage",{})
        self.day=now.date().isoformat()
        self.cache=read(DATA/"api_cache.json",{})
        self.shared=read(ROOT/"data"/"league_results.json",{})
        self.fixture_cache={}
        self.fit_cache={}
        pipeline.reset_budget()
    def get(self,path):
        if not self.key or self.calls>=self.limit or self.usage.get(self.day,0)>=self.daily_limit:return []
        left=pipeline._api.get("remaining")
        if left is not None and left<750:return []
        self.calls+=1;self.usage[self.day]=self.usage.get(self.day,0)+1
        data=pipeline.api_get(path,self.key)
        return data.get("response") or [] if data.get("_status")==200 and not data.get("errors") else []
    def candidates(self,date):
        if date not in self.fixture_cache:self.fixture_cache[date]=self.get("/fixtures?date="+date+"&timezone=Asia/Shanghai")
        return self.fixture_cache[date]
    def match(self,row):
        cutoff=dt(row["cutoff"])
        if not cutoff:return None
        candidates=[]
        # Official endTime is the sales cutoff, not kickoff.
        for day in {cutoff.date().isoformat(),(cutoff+timedelta(hours=1)).date().isoformat()}:
            for f in self.candidates(day):
                t=f.get("teams",{}); raw=dt((f.get("fixture") or {}).get("date"))
                if not raw or not 0<=(raw-cutoff).total_seconds()<=3600:continue
                if not (pipeline.alias_hits(row["home"],(t.get("home") or {}).get("name","")) and pipeline.alias_hits(row["away"],(t.get("away") or {}).get("name",""))):continue
                candidates.append(f)
        unique={f["fixture"]["id"]:f for f in candidates if f.get("fixture",{}).get("id")}
        return next(iter(unique.values())) if len(unique)==1 else None
    def get_rows(self,league,season):
        token=f"{league}-{season}"
        existing=self.cache.get(token,{})
        shared=self.shared.get(token,{})
        fetched=dt(existing.get("fetched_at"))
        rows=existing.get("rows") or shared.get("rows") or []
        fresh=fetched and self.now-fetched<timedelta(hours=24)
        if not fresh and self.key:
            resp=self.get(f"/fixtures?league={league}&season={season}&status=FT")
            if resp:
                parsed=[]
                for item in resp:
                    t=item.get("teams") or {}; scores=item.get("goals") or {}; f=item.get("fixture") or {}
                    h=(t.get("home") or {}).get("id");a=(t.get("away") or {}).get("id")
                    gh=scores.get("home");ga=scores.get("away");when=f.get("date")
                    if h and a and gh is not None and ga is not None and dt(when):parsed.append({"h":h,"a":a,"gh":gh,"ga":ga,"t":when})
                if parsed:rows=parsed;self.cache[token]={"rows":parsed,"fetched_at":stamp(self.now)}
        return [(r["h"],r["a"],r["gh"],r["ga"],dt(r["t"])) for r in rows if dt(r.get("t")) and dt(r["t"])<self.now-timedelta(hours=3)]
    def rates(self,row):
        f=self.match(row)
        if not f:return None
        league=(f.get("league") or {}).get("id");season=(f.get("league") or {}).get("season")
        teams=f.get("teams") or {};hid=(teams.get("home") or {}).get("id");aid=(teams.get("away") or {}).get("id")
        if not league or not isinstance(season,int) or not hid or not aid:return None
        token=(league,season)
        if token not in self.fit_cache:
            rows=self.get_rows(league,season-1)+self.get_rows(league,season)
            self.fit_cache[token]=pipeline.fit_dixon_coles(list(set(rows)),self.now)
        return pipeline.lambdas_from_fit(self.fit_cache[token],hid,aid)
    def save(self):
        if self.calls:write(DATA/"api_cache.json",self.cache)

def capture(row,fixtures,now,rates=None,observed_round=None):
    observed_round=observed_round or dt(stamp(now))
    if now<dt(EPOCH_START) or row.get("status")!="selling" or not dt(row["cutoff"]) or dt(row["cutoff"])<=now:return None
    if rates is None:rates=official_history_rates(row,fixtures,now)
    model=model_distributions(*rates,row["line"]) if rates else {}
    markets={}
    for k,opts in OPTIONS.items():
        mr=row["markets"].get(k,{})
        if mr.get("status")!="selling":continue
        sp=mr.get("ref_sp",{})
        observed=dt(mr.get("observed_at"));cutoff=dt(row["cutoff"])
        if observed is None or observed!=observed_round or not dt(EPOCH_START)<=observed<=now<cutoff or now-observed>timedelta(minutes=5):continue
        market=devig(sp,opts)
        if not market:continue
        modeled=model.get(k)
        p={s:.2*modeled[s]+.8*market[s] for s in opts} if modeled else market
        ranked=sorted(opts,key=lambda s:-p[s])
        pair=None
        if k=="goals":
            span=max(range(len(opts)-1),key=lambda i:p[opts[i]]+p[opts[i+1]])
            pair=sorted(opts[span:span+2],key=lambda x:-p[x])
        markets[k]={"p":{s:round(v*100,2) for s,v in p.items()},"ranked":ranked,"pair":pair,
                    "ref_sp":dict(sp),"preclose_sp":dict(mr.get("preclose_sp",{})),"sp_observed_at":mr["observed_at"],"display_ref_sp":mr.get("display_ref_sp",{}),"kind":"dc20_market80" if modeled else "market_baseline"}
    if not markets:return None
    return {"id":row["id"],"date":row["date"],"issue":row["issue"],"captured_at":stamp(now),"cutoff":row["cutoff"],
            "research_epoch":EPOCH,"epoch_started_at":EPOCH_START,"version":MODEL_VERSION,"markets":markets,"rates":list(rates) if rates else None,"pre_match_line":row["line"],"research_lineup_revision":row.get("research_lineup_revision")}

def strategy_picks(pred):
    m=pred["markets"];out=[]
    for k,n,name in [("handicap",1,"方向单向"),("handicap",2,"方向双向"),("goals",1,"进球数首选"),("goals",2,"进球数双选"),("score",1,"比分首选"),("score",3,"比分前三"),("odd_even",1,"上下单双"),("half_full",1,"半全场")]:
        if k in m:
            # Equal budget in all simulations, normalize selection weights. For goals rank 2 options, not an arbitrary interval.
            out.append((name,k,(m[k].get("pair") or m[k]["ranked"][:n]) if k=="goals" and n==2 else m[k]["ranked"][:n],m[k]["kind"]))
    return out

def amount(value):return value.quantize(Decimal("0.01"),rounding=ROUND_HALF_EVEN)
def evaluate(legs,fixtures,now=None):
    # This is a research-only fixed-budget portfolio, not a ticket order.
    if not legs:return None
    units=math.prod(len(l["picks"]) for l in legs)
    if not units:return None
    parts=[]
    for l in legs:
        row=fixtures.get(l["id"],{});m=north_market_result(row,l["market"],l["id"],l.get("issue"),l.get("cutoff"),l.get("locked_at"),now or datetime.now(CST))
        if not m:return None
        observed=dt(l.get("sp_observed_at"));locked=dt(l.get("locked_at"));pre=l.get("preclose_sp") or {}
        if not observed or not locked or not dt(EPOCH_START)<=observed<=locked or set(pre)!=set(l["picks"]) or any(number(v) is None or number(v)<=0 for v in pre.values()):return None
        if l["market"] not in OPTIONS or any(p not in OPTIONS[l["market"]] for p in l["picks"]) or len(set(l["picks"]))!=len(l["picks"]):return None
        if m.get("status")=="void":parts.append((True,Decimal(1),len(l["picks"]),True))
        elif m.get("status")=="settled" and m.get("winning") in OPTIONS[l["market"]] and number(m.get("draw_sp")) and number(m["draw_sp"])>0:
            parts.append((m["winning"] in l["picks"],Decimal(m["draw_sp"]),1,False))
        else:return None
    if all(v[3] for v in parts):return {"status":"void","cost":float(BASE),"return":float(BASE),"net":0,"hit":None}
    stake=BASE
    win=all(v[0] for v in parts)
    if not win:payout=Decimal(0)
    else:
        multiple=math.prod(v[1] for v in parts)*Decimal(".65")
        if len(parts)==1:multiple=max(Decimal(1),multiple)
        payout=amount(stake/Decimal(units)*Decimal(math.prod(v[2] for v in parts))*multiple)
    return {"status":"settled","cost":float(stake),"return":float(payout),"net":float(amount(payout-stake)),"hit":win}

def make_orders(history,now,observed_at=None):
    observed_at=observed_at or dt(stamp(now))
    preds=history["predictions"];orders=history.setdefault("simulations",{})
    def current_leg(p,market,picks):
        row=history["fixtures"].get(p["id"],{})
        mr=row.get("markets",{}).get(market,{})
        observed=dt(mr.get("observed_at"));cutoff=dt(row.get("cutoff"));captured=dt(p.get("captured_at"))
        if not active_epoch(p) or not all((observed,cutoff,captured)) or not dt(EPOCH_START)<=captured<=now<cutoff or not dt(EPOCH_START)<=observed<=now or observed!=observed_at or now-observed>timedelta(minutes=5):return None
        if row.get("status")!="selling" or mr.get("status")!="selling" or p.get("cutoff")!=row.get("cutoff") or p.get("issue")!=row.get("issue") or p.get("pre_match_line")!=row.get("line"):return None
        exact=mr.get("preclose_sp") or {}
        if not picks or any(number(exact.get(k)) is None or number(exact[k])<=0 for k in picks):return None
        return {"id":p["id"],"market":market,"picks":list(picks),"issue":p["issue"],"cutoff":p["cutoff"],"locked_at":stamp(now),"preclose_sp":{k:exact[k] for k in picks},"sp_observed_at":mr["observed_at"]}
    for uid,p in preds.items():
        for strategy,market,picks,kind in strategy_picks(p):
            key=f"{uid}:{strategy}"
            if key in orders:continue
            leg=current_leg(p,market,picks)
            if leg:orders[key]={"id":key,"date":p["date"],"strategy":strategy,"kind":kind,"created_at":stamp(now),"research_epoch":EPOCH,"legs":[leg]}
    dates=sorted({p["date"] for p in preds.values() if active_epoch(p)})
    for day in dates:
        group=sorted((p for p in preds.values() if p["date"]==day),key=lambda p:p["id"])
        for market in ("handicap","goals","score"):
            valid=[(p,current_leg(p,market,p["markets"][market]["ranked"][:1])) for p in group if market in p["markets"]]
            valid=[(p,l) for p,l in valid if l is not None]
            for size in (2,3):
                key=f"{day}:{market}:{size}"
                if key in orders or len(valid)<size:continue
                combo=valid[:size]
                if len({p["issue"] for p,l in combo})!=1:continue
                orders[key]={"id":key,"date":day,"strategy":f"{market} {size}串1","kind":"dc20_market80" if all(p["markets"][market]["kind"]=="dc20_market80" for p,l in combo) else "market_baseline","created_at":stamp(now),"research_epoch":EPOCH,"legs":[l for p,l in combo]}
    return orders

def ledger(history,now,observed_at=None):
    orders=make_orders(history,now,observed_at); summaries={};records=[]
    for order in orders.values():
        if order.get("research_epoch")!=EPOCH:continue
        result=order.get("settlement") or evaluate(order["legs"],history["fixtures"],now)
        if result is not None and not order.get("settlement"):
            order["settlement"]=result
            order["official_results"]=[dict(history["fixtures"][l["id"]]["markets"][l["market"]]) for l in order["legs"]]
        resolved=order|{"settlement":result}
        records.append(resolved)
        k=(order["strategy"],order["kind"])
        s=summaries.setdefault(k,{"strategy":k[0],"kind":k[1],"count":0,"hits":0,"cost":0,"return":0,"pending":0,"void":0})
        if result is None:s["pending"]+=1;continue
        if result["status"]=="void":s["void"]+=1;continue
        s["count"]+=1;s["hits"]+=int(result["hit"]);s["cost"]+=result["cost"];s["return"]+=result["return"]
    for s in summaries.values():
        s["net"]=round(s["return"]-s["cost"],2);s["roi"]=round(100*s["net"]/s["cost"],2) if s["cost"] else None
    return {"research_epoch":EPOCH,"epoch_started_at":EPOCH_START,"schema":1,"type":"beidan-paper-only","unit":100,"start":history["start"],"records":records,"summary":list(summaries.values())}

def update(sources,issues,now,history=None,api_key=None,clock=None):
    now=dt(stamp(now))
    clock=clock or (lambda:now)
    history=history or {"schema":1,"start":now.date().isoformat(),"fixtures":{},"predictions":{},"simulations":{},"research_epoch":EPOCH,"epoch_started_at":EPOCH_START}
    if not active_epoch(history):raise ValueError("active North research epoch required; keep legacy archive separate")
    errors=[];ready=set()
    for issue in issues:
        data=sources.get(issue,{})
        if 200 not in data:errors.append(issue+" 缺胜平负官方源");continue
        try:
            history["fixtures"].update(merge_issue(data,issue,now,history["fixtures"]))
            if set(data)==set(MARKETS):ready.add(issue)
            else:errors.append(issue+" 部分玩法缺数据")
        except (ValueError,ET.ParseError) as exc:errors.append(issue+" "+str(exc))
    helper=NorthAPI(api_key,history,now) if api_key else None
    if ready:
        for row in history["fixtures"].values():
            if row["issue"] not in ready or row["id"] in history["predictions"]:continue
            rates=helper.rates(row) if helper and row["status"]=="selling" and dt(row["cutoff"])>now else None
            if any(dt(m.get("observed_at"))==now for m in row.get("markets",{}).values()):
                p=capture(row,history["fixtures"],clock(),rates,now)
            else:p=None
            if p:history["predictions"][row["id"]]=p
    # In a stale cache a former sales state must never appear active after the cutoff.
    for row in history["fixtures"].values():
        if row["status"] in ("selling","scheduled") and dt(row["cutoff"])<=now:row["status"]="pending"
    if helper:helper.save()
    paper=ledger(history,clock(),now)
    current=[r for r in history["fixtures"].values() if r["issue"]==issues[0]]
    board={"research_epoch":EPOCH,"epoch_started_at":EPOCH_START,"schema":1,"type":"beidan","source":PAGE,"updated_at":stamp(now),"issues":issues,
           "current_issue":issues[0],"current_count":len(current),"on_sale":sum(r["status"]=="selling" and dt(r["cutoff"])>now for r in history["fixtures"].values()),
           "settled":sum(r["status"]=="settled" for r in current),"pending":sum(r["status"]=="pending" for r in current),
           "all_count":len(history["fixtures"]),"all_settled":sum(r["status"]=="settled" for r in history["fixtures"].values()),
           "void":sum(r["status"]=="void" for r in current),"all_void":sum(r["status"]=="void" for r in history["fixtures"].values()),"has_errors":bool(errors),"errors":errors,"model_version":MODEL_VERSION,"prediction_count":len(history["predictions"]),"api_calls":helper.calls if helper else 0}
    # Independent research readout; no changes to first-lock forecasts or ledger.
    from north_paper_combo import report as north_research_report
    research_audit={}
    if os.environ.get("MATCHPREDICT_RESEARCH_AGGREGATES_AUTHORIZED")=="true":
        from north_paper_store import read_private_aggregate
        research_audit=read_private_aggregate(os.environ.get("MATCHPREDICT_PRIVATE_BD_DB"))
    board["paper_filter"]=north_research_report(board,history,now,OPTIONS,model_distributions,audit=research_audit)
    return board,history,paper

def main():
    now=datetime.now(CST)
    old=read(DATA/"history.json",None)
    try:
        txt=fetch(INDEX).decode("utf-8-sig").strip()
        issues=list(dict.fromkeys(x.strip() for x in txt.split(",") if re.fullmatch(r"\d{5}",x.strip())))[:2]
        if not issues:raise ValueError("no official issue number")
    except Exception as exc:
        oldboard=read(DATA/"board.json",{})
        oldboard.update(has_errors=True,errors=["官方期号更新失败"],checked_at=stamp(now))
        if oldboard.get("schema"):write(DATA/"board.json",oldboard)
        print("Beidan index unavailable:",type(exc).__name__);return
    # Recheck older still-unsettled issues if they have fallen out of the current/previous list.
    older=sorted({r["issue"] for r in (old or {}).get("fixtures",{}).values() if r.get("status")=="pending" and r["issue"] not in issues},reverse=True)[:2]
    issues+=older
    sources={i:{} for i in issues}
    def get(pair):
        issue,game=pair
        try:return issue,game,fetch(xml_url(issue,game))
        except Exception:return issue,game,None
    with ThreadPoolExecutor(max_workers=4) as pool:
        for issue,g,b in pool.map(get,[(i,g) for i in issues for g in MARKETS]):
            if b:sources[issue][g]=b
    board,h,l=update(sources,issues,datetime.now(CST),old,os.environ.get("API_FOOTBALL_KEY"),clock=lambda:datetime.now(CST))
    missing=[f"{i}/{g}" for i in issues for g in MARKETS if g not in sources[i]]
    if missing:
        board["has_errors"]=True;board["errors"]+=["部分玩法来源未返回："+",".join(missing)]
    write(DATA/"history.json",h);write(DATA/"ledger.json",l);write(DATA/"board.json",board)
    print("Beidan",board)

if __name__=="__main__":main()
