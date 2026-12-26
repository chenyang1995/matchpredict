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
    # One short try. A slow official page must not hold up the faster fixture lists.
    req=urllib.request.Request(url+sep+"dt="+str(int(time.time()*1000)),headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36","Referer":PAGE,"Cache-Control":"no-cache","Accept":"application/xml,text/xml,text/plain,*/*"})
    with urllib.request.urlopen(req,timeout=8) as r:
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

def north_alias(chinese, english):
    target=pipeline.norm_en(english)
    if "喷气机" in (chinese or "") and "jet" not in target:
        return False
    if pipeline.alias_hits(chinese, english):
        return True
    # Beidan pages use longer club names than the Jingcai short names.
    for key in sorted(pipeline.ALIASES, key=len, reverse=True):
        if len(key) >= 2 and key != chinese and key in (chinese or ""):
            if pipeline.alias_hits(key, english):
                return True
    return False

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
    """Own research cache, with the common provider's real quota protection."""
    def __init__(self,key,history,now):
        self.key=key
        self.history=history
        self.now=now
        self.calls=0
        # Preserve the old local-day audit; new usage follows provider UTC day.
        self.usage=history.setdefault("api_usage_utc",{})
        self.day=now.astimezone(timezone.utc).date().isoformat()
        self.cache=read(DATA/"api_cache.json",{})
        self.shared=read(ROOT/"data"/"league_results.json",{})
        self.fixture_cache={}
        self.fit_cache={}
        jc_board=read(ROOT/"data"/"board.json",{})
        self.jc_rows=[r for section in ("primary","secondary","board") for r in jc_board.get(section,[]) if isinstance(r,dict) and r.get("sale_verified") is True and not r.get("started")]
        self.budget_configured=False
        self.blocked=False
        pipeline.reset_budget()
    def get(self,path):
        if not self.key:return []
        # Cached, genuine same-run data remains readable even if a later call
        # reaches the provider's shared reserve. No extra request is made.
        if self.blocked and path not in pipeline._api.get("cache",{}):return []
        before=pipeline._api.get("spent",0)
        data=pipeline.api_get(path,self.key)
        used=max(0,pipeline._api.get("spent",0)-before)
        if used:
            self.calls+=used
            self.usage[self.day]=self.usage.get(self.day,0)+used
        # First normal fixture lookup provides actual quota headers. Plan once
        # against JC's real still-open schedule; never request just for quota.
        if not self.budget_configured and pipeline._api.get("remaining") is not None:
            pipeline.configure_model_budget(self.jc_rows,self.now)
            self.budget_configured=True
        if data.get("_local_budget") or data.get("_status")==429 or pipeline._api.get("provider_limited"):
            self.blocked=True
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
                if not (north_alias(row["home"],(t.get("home") or {}).get("name","")) and north_alias(row["away"],(t.get("away") or {}).get("name",""))):continue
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
            if self.blocked:return None
            rows=self.get_rows(league,season-1)+self.get_rows(league,season)
            if self.blocked:return None
            self.fit_cache[token]=pipeline.fit_dixon_coles(list(set(rows)),self.now)
        return pipeline.lambdas_from_fit(self.fit_cache[token],hid,aid)
    def save(self):
        if self.calls:write(DATA/"api_cache.json",self.cache)

def research_lineup_key(blocks):
    teams={}
    for block in blocks or []:
        tid=(block.get("team") or {}).get("id")
        players=sorted(str((p.get("player") or {}).get("id")) for p in block.get("startXI") or [] if (p.get("player") or {}).get("id"))
        if tid is not None and len(players)==11:teams[str(tid)]=players
    if len(teams)!=2:return None
    import hashlib,json
    return hashlib.sha256(json.dumps(teams,sort_keys=True).encode()).hexdigest()[:24]

def rescore_market_lock(pred,row,rates,now):
    """Keep the first lock. When the model later matches, publish a separate revision."""
    if not pred or not rates or not row:
        return None
    markets_in=pred.get("markets") or {}
    if markets_in and all((item or {}).get("kind")=="dc20_market80" for item in markets_in.values()):
        return None
    model=model_distributions(*rates,row["line"])
    markets={}
    for k,old in markets_in.items():
        opts=OPTIONS.get(k)
        sp=old.get("ref_sp") or {}
        market=devig(sp,opts) if opts else None
        modeled=model.get(k)
        if not opts or not market or not modeled:
            continue
        p={s:.2*modeled[s]+.8*market[s] for s in opts}
        ranked=sorted(opts,key=lambda s:-p[s])
        pair=None
        if k=="goals":
            span=max(range(len(opts)-1),key=lambda i:p[opts[i]]+p[opts[i+1]])
            pair=sorted(opts[span:span+2],key=lambda x:-p[x])
        markets[k]={**old,"p":{s:round(v*100,2) for s,v in p.items()},"ranked":ranked,"pair":pair,"kind":"dc20_market80"}
    if not markets:
        return None
    return {**pred,"markets":markets,"rates":list(rates),"rescored_after_model":True,"rescored_at":stamp(now)}

def revise_prediction(pred,row,rates,now):
    """Rescore a pre-lineup lock after the published XI. The original lock stays for settlement."""
    if not pred or not rates or not row.get("research_lineup_revision"):return None
    if pred.get("research_lineup_revision")==row.get("research_lineup_revision"):return None
    model=model_distributions(*rates,row["line"])
    markets={}
    for k,old in (pred.get("markets") or {}).items():
        opts=OPTIONS.get(k)
        sp=old.get("ref_sp") or {}
        market=devig(sp,opts) if opts else None
        modeled=model.get(k)
        if not opts or not market:continue
        p={s:.2*modeled[s]+.8*market[s] for s in opts} if modeled else market
        ranked=sorted(opts,key=lambda s:-p[s])
        pair=None
        if k=="goals":
            span=max(range(len(opts)-1),key=lambda i:p[opts[i]]+p[opts[i+1]])
            pair=sorted(opts[span:span+2],key=lambda x:-p[x])
        markets[k]={**old,"p":{s:round(v*100,2) for s,v in p.items()},"ranked":ranked,"pair":pair,"kind":"dc20_market80" if modeled else old.get("kind")}
    if not markets:return None
    return {**pred,"markets":markets,"rates":list(rates),"research_lineup_revision":row.get("research_lineup_revision"),"rescored_after_lineup":True,"rescored_at":stamp(now)}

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
    from beidan_ticket import paper_settle
    return paper_settle(parts, BASE, units)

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
    # Model revisions stay separate from the first market-baseline lock.
    def saved_leg(p,market,picks):
        row=history["fixtures"].get(p["id"],{})
        saved=(p.get("markets") or {}).get(market) or {}
        mr=row.get("markets",{}).get(market,{})
        cutoff=dt(row.get("cutoff"));locked=dt(p.get("rescored_at") or p.get("captured_at"))
        observed=dt(saved.get("sp_observed_at") or mr.get("observed_at"))
        if not active_epoch(p) or not all((cutoff,locked,observed)) or not dt(EPOCH_START)<=observed<=locked<cutoff or now>=cutoff:return None
        if row.get("status")!="selling" or p.get("cutoff")!=row.get("cutoff") or p.get("issue")!=row.get("issue") or p.get("pre_match_line")!=row.get("line"):return None
        exact=saved.get("preclose_sp") or {}
        if not picks or any(number(exact.get(k)) is None or number(exact[k])<=0 for k in picks):return None
        return {"id":p["id"],"market":market,"picks":list(picks),"issue":p["issue"],"cutoff":p["cutoff"],"locked_at":stamp(locked),"preclose_sp":{k:exact[k] for k in picks},"sp_observed_at":saved.get("sp_observed_at") or mr.get("observed_at")}
    revisions=history.get("prediction_revisions") or {}
    for uid,rev in revisions.items():
        if not isinstance(rev,dict) or not rev.get("rescored_after_model"):continue
        if (rev.get("markets") or {}).get("handicap",{}).get("kind")!="dc20_market80":continue
        for strategy,market,picks,kind in strategy_picks(rev):
            key=f"{uid}:{strategy}:dc20_market80"
            if key in orders:continue
            leg=saved_leg(rev,market,picks)
            if leg:orders[key]={"id":key,"date":rev["date"],"strategy":strategy,"kind":"dc20_market80","created_at":stamp(now),"research_epoch":EPOCH,"legs":[leg]}
    for day in sorted({rev.get("date") for rev in revisions.values() if isinstance(rev,dict) and active_epoch(rev)}):
        group=sorted((rev for rev in revisions.values() if isinstance(rev,dict) and rev.get("date")==day and rev.get("rescored_after_model") and (rev.get("markets") or {}).get("handicap",{}).get("kind")=="dc20_market80"),key=lambda p:p["id"])
        for market in ("handicap","goals","score"):
            valid=[(p,saved_leg(p,market,p["markets"][market]["ranked"][:1])) for p in group if market in p.get("markets",{})]
            valid=[(p,l) for p,l in valid if l is not None]
            for size in (2,3):
                key=f"{day}:{market}:{size}:dc20_market80"
                if key in orders or len(valid)<size:continue
                combo=valid[:size]
                if len({p["issue"] for p,l in combo})!=1:continue
                orders[key]={"id":key,"date":day,"strategy":f"{market} {size}串1","kind":"dc20_market80","created_at":stamp(now),"research_epoch":EPOCH,"legs":[l for p,l in combo]}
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

PUBLIC_PAGES={200:"https://trade.500.com/bjdc/",230:"https://trade.500.com/bjdc/project_fq_jq.php",250:"https://trade.500.com/bjdc/project_fq_bf.php",210:"https://trade.500.com/bjdc/project_fq_ds.php",240:"https://trade.500.com/bjdc/project_fq_bq.php"}
PUBLIC_LABELS={
    "handicap":{"胜":"3","平":"1","负":"0"},
    "goals":{**{str(i):str(i) for i in range(7)},"7+":"7+"},
    "score":{**{s:s for s in SCORES},"胜其他":"胜其它","平其他":"平其它","负其他":"负其它"},
    "odd_even":{"上+单":"上单","上+双":"上双","下+单":"下单","下+双":"下双","上单":"上单","上双":"上双","下单":"下单","下双":"下双"},
    "half_full":{"胜-胜":"3-3","胜-平":"3-1","胜-负":"3-0","平-胜":"1-3","平-平":"1-1","平-负":"1-0","负-胜":"0-3","负-平":"0-1","负-负":"0-0"},
}

def fetch_public(url):
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36","Referer":"https://trade.500.com/bjdc/","Cache-Control":"no-cache"})
    with urllib.request.urlopen(req,timeout=15) as r:
        raw=r.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:raise ValueError("oversize source")
    return raw.decode("gb18030","replace")

def public_issue(html):
    found=re.search(r'<option[^>]*value="(\d{5})"[^>]*selected',html) or re.search(r"第\s*(\d{5})\s*期",html)
    return found.group(1) if found else None

def parse_public_market(html,game,now):
    market=MARKETS[game]
    labels=PUBLIC_LABELS[market]
    issue=public_issue(html)
    if not issue:raise ValueError("public issue missing")
    out={}
    for block in re.split(r"value=\"\{index:'",html)[1:]:
        head=re.match(r"(\d+)',leagueName:'([^']*)',homeTeam:'([^']*)',guestTeam:'([^']*)'",block)
        if not head:continue
        end=re.search(r"endTime:'([^']*)'",block)
        day=re.search(r"scheduleDate:'([^']*)'",block)
        line_m=re.search(r"rangqiuNum:'?(-?\d+)'?",block)
        cutoff=dt((end.group(1) if end else "").replace(" ","T")+":00+08:00") if end and re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}",end.group(1) or "") else None
        if not cutoff or not day or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",day.group(1) or ""):continue
        home,away=head.group(3).strip(),head.group(4).strip()
        if not home or not away:continue
        no=int(head.group(1))
        kick=re.search(r'title="比赛时间：(\d{2}:\d{2})"',block)
        kickoff=f"{day.group(1)}T{kick.group(1)}:00+08:00" if kick else stamp(cutoff)
        sp={}
        for label,raw in re.findall(r'<input[^>]*class="chbox"[^>]*value="([^"]+)"[\s\S]*?<span class="sp_value[^"]*">([^<]*)</span>',block):
            key=labels.get(label)
            value=number(re.sub(r"\s+","",raw))
            if key and value is not None and value>1:sp[key]=value
        disabled="disabled:'yes'" in block[:240]
        status="scheduled" if disabled and cutoff>now else "selling" if cutoff>now and sp else "pending" if cutoff<=now else "scheduled"
        uid=f"{issue}-{no:04d}"
        out[uid]={"id":uid,"issue":issue,"no":no,"date":day.group(1),"cutoff":stamp(cutoff),"kickoff":kickoff,
                  "league":head.group(2).strip(),"home":home,"away":away,"line":int(line_m.group(1)) if line_m else 0,
                  "status":status,"score":None,"half":None,"source_kind":"public",
                  "market":{"status":"selling" if status=="selling" and sp else status,"ref_sp":{k:float(v) for k,v in sp.items()} if status=="selling" else {},
                            "display_ref_sp":{k:str(v) for k,v in sp.items()} if status=="selling" else {},
                            "source":PUBLIC_PAGES[game],"fixture_id":uid,"issue":issue,"market":market,
                            "official_confirmation":False,"confirmed_at":None,"observed_at":stamp(now),
                            "preclose_sp":{k:str(v) for k,v in sp.items()} if status=="selling" and set(sp)==set(OPTIONS[market]) else {}}}
    if not out:raise ValueError("public market empty")
    return issue,out

def attach_public_scores(fixtures):
    public=read(DATA/"public_schedule.json",{})
    scores={(r.get("issue"),r.get("no")):r for r in public.get("rows") or [] if isinstance(r,dict)}
    for row in fixtures.values():
        hit=scores.get((row["issue"],row["no"])) or {}
        if hit.get("kickoff"):row["kickoff"]=hit["kickoff"]
        score=hit.get("score")
        if isinstance(score,str) and re.fullmatch(r"\d{1,2}:\d{1,2}",score) and dt(row["cutoff"]) and dt(row["cutoff"])<=datetime.now(CST):
            row["score"]=score

def update_public(pages,now,history=None,api_key=None):
    now=dt(stamp(now))
    history=history or {"schema":1,"start":now.date().isoformat(),"fixtures":{},"predictions":{},"simulations":{},"research_epoch":EPOCH,"epoch_started_at":EPOCH_START}
    if not active_epoch(history):raise ValueError("active North research epoch required; keep legacy archive separate")
    parsed={}
    errors=[]
    issue=None
    for game,html in pages.items():
        try:
            got,rows=parse_public_market(html,game,now)
            issue=issue or got
            if got!=issue:raise ValueError("public issue mismatch")
            parsed[game]=rows
        except ValueError as exc:
            errors.append(MARKETS.get(game,str(game))+" "+str(exc))
    if 200 not in parsed:raise ValueError("public handicap market missing")
    return update_public_rows(parsed,issue,now,history,api_key,PUBLIC_PAGES[200],errors)

def update_public_rows(parsed,issue,now,history=None,api_key=None,source=None,errors=None):
    now=dt(stamp(now))
    history=history or {"schema":1,"start":now.date().isoformat(),"fixtures":{},"predictions":{},"simulations":{},"research_epoch":EPOCH,"epoch_started_at":EPOCH_START}
    if not active_epoch(history):raise ValueError("active North research epoch required; keep legacy archive separate")
    errors=list(errors or [])
    if 200 not in parsed:raise ValueError("public handicap market missing")
    merged={}
    for uid,base in parsed[200].items():
        row={k:v for k,v in base.items() if k!="market"}
        row["markets"]={"handicap":base["market"]}
        for game,rows in parsed.items():
            if game==200 or uid not in rows:continue
            other=rows[uid]
            if any(other[k]!=row[k] for k in ("issue","no","home","away","date")):
                errors.append(f"{row['no']} 玩法场次不一致")
                continue
            row["markets"][MARKETS[game]]=other["market"]
            if other.get("line") and not row.get("line"):row["line"]=other["line"]
        old=history["fixtures"].get(uid,{})
        if old.get("score") and not row.get("score"):row["score"]=old["score"]
        if old.get("half"):row["half"]=old["half"]
        for market,prev in (old.get("markets") or {}).items():
            if prev.get("official_confirmation") is True and prev.get("status") in ("settled","void"):
                row["markets"][market]=prev
        merged[uid]=row
    history["fixtures"].update(merged)
    attach_public_scores(history["fixtures"])
    helper=NorthAPI(api_key,history,now) if api_key else None
    revisions=history.setdefault("prediction_revisions",{})
    for row in history["fixtures"].values():
        if row.get("source_kind")!="public" or row["issue"]!=issue:continue
        selling=row["status"]=="selling" and dt(row["cutoff"])>now
        rates=helper.rates(row) if helper and selling else None
        previous=history["predictions"].get(row["id"])
        if previous:
            current=revisions.get(row["id"]) or previous
            revised=revise_prediction(current,row,rates,now) if selling else None
            if not revised and selling:
                revised=rescore_market_lock(current,row,rates,now)
            if revised:revisions[row["id"]]=revised
            continue
        if selling and any(m.get("observed_at")==stamp(now) for m in row.get("markets",{}).values()):
            pred=capture(row,history["fixtures"],now,rates,now)
            if pred:history["predictions"][row["id"]]=pred
    for row in history["fixtures"].values():
        if row["status"] in ("selling","scheduled") and dt(row["cutoff"])<=now:row["status"]="pending"
    if helper:helper.save()
    paper=ledger(history,now,now)
    current=[r for r in history["fixtures"].values() if r["issue"]==issue]
    board={"research_epoch":EPOCH,"epoch_started_at":EPOCH_START,"schema":1,"type":"beidan","source":source or PUBLIC_PAGES[200],"updated_at":stamp(now),"issues":[issue],
           "current_issue":issue,"current_count":len(current),"on_sale":sum(r["status"]=="selling" and dt(r["cutoff"])>now for r in history["fixtures"].values()),
           "settled":sum(r["status"]=="settled" for r in current),"pending":sum(r["status"]=="pending" for r in current),
           "all_count":len(history["fixtures"]),"all_settled":sum(r["status"]=="settled" for r in history["fixtures"].values()),
           "void":sum(r["status"]=="void" for r in current),"all_void":sum(r["status"]=="void" for r in history["fixtures"].values()),
           "has_errors":bool(errors),"errors":errors,"model_version":MODEL_VERSION,"prediction_count":len(history["predictions"]),"api_calls":helper.calls if helper else 0}
    from north_paper_combo import report as north_research_report
    board["paper_filter"]=north_research_report(board,history,now,OPTIONS,model_distributions,audit={})
    return board,history,paper

def adopt_public_locks(history):
    official={(row.get("issue"),row.get("no")):uid for uid,row in history.get("fixtures",{}).items() if row.get("source_kind")!="public"}
    for uid,row in list(history.get("fixtures",{}).items()):
        if row.get("source_kind")!="public":continue
        target=official.get((row.get("issue"),row.get("no")))
        if not target:continue
        pred=history.get("predictions",{}).pop(uid,None)
        if pred and target not in history["predictions"]:
            history["predictions"][target]={**pred,"id":target}
        history["fixtures"].pop(uid,None)

def save_north(board,history,paper,now):
    snapshot=stamp(now)
    for doc in (board,history,paper):
        doc["snapshot_id"]=snapshot
        doc["research_epoch"]=EPOCH
        doc["epoch_started_at"]=EPOCH_START
    write(DATA/"history.json",history);write(DATA/"ledger.json",paper);write(DATA/"board.json",board)


OKOOO_PAGE="https://www.okooo.com/danchang/"

def fetch_okooo():
    req=urllib.request.Request(OKOOO_PAGE,headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36","Referer":OKOOO_PAGE,"Cache-Control":"no-cache"})
    with urllib.request.urlopen(req,timeout=15) as r:
        raw=r.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:raise ValueError("oversize source")
    return raw.decode("gb18030","replace")

def parse_okooo_handicap(html,now):
    issue_m=re.search(r'<option[^>]*value="(\d{5})"[^>]*selected',html)
    if not issue_m:raise ValueError("okooo issue missing")
    issue=issue_m.group(1)
    out={}
    for block in re.split(r'<tr class="alltrObj',html)[1:]:
        no_m=re.search(r'<span class="xh"><i>(\d+)</i>',block)
        league_m=re.search(r'class="ls"[^>]*title="([^"]*)"',block)
        time_m=re.search(r'title="比赛时间：(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})',block)
        end_m=re.search(r'endTime="(\d{2}-\d{2}) (\d{2}:\d{2})"',block)
        home_m=re.search(r'class="homenameobj homename"[^>]*>([^<]+)<',block)
        away_m=re.search(r'class="awaynameobj awayname"[^>]*>([^<]+)<',block)
        line_m=re.search(r'class="handicapobj[^"]*">\(([+-]?\d+)\)<',block)
        if not (no_m and time_m and home_m and away_m):continue
        day,clock=time_m.group(1),time_m.group(2)
        kickoff=f"{day}T{clock}:00+08:00"
        if end_m:
            cutoff=dt(f"{day[:4]}-{end_m.group(1)}T{end_m.group(2)}:00+08:00")
        else:
            cutoff=dt(kickoff)
        if not cutoff:continue
        sp={}
        for key,label in (("3","c1"),("1","c3"),("0","c5")):
            anchor=re.search(rf'name="{label}"[\s\S]*?</a>',block)
            piece=None
            if anchor:
                piece=re.search(r'<em class="pltxt">([^<]*)</em>',anchor.group(0)) or re.search(r'<em>(\d+\.\d+)</em>',anchor.group(0))
            value=number(piece.group(1)) if piece else None
            if value is not None and value>1:sp[key]=value
        no=int(no_m.group(1))
        status="selling" if cutoff>now and len(sp)==3 else "pending" if cutoff<=now else "scheduled"
        uid=f"{issue}-{no:04d}"
        out[uid]={"id":uid,"issue":issue,"no":no,"date":day,"cutoff":stamp(cutoff),"kickoff":kickoff,
                  "league":(league_m.group(1).strip() if league_m else ""),"home":home_m.group(1).strip(),"away":away_m.group(1).strip(),
                  "line":int(line_m.group(1)) if line_m else 0,"status":status,"score":None,"half":None,"source_kind":"public",
                  "market":{"status":"selling" if status=="selling" else status,"ref_sp":{k:float(v) for k,v in sp.items()} if status=="selling" else {},
                            "display_ref_sp":{k:str(v) for k,v in sp.items()} if status=="selling" else {},
                            "source":OKOOO_PAGE,"fixture_id":uid,"issue":issue,"market":"handicap",
                            "official_confirmation":False,"confirmed_at":None,"observed_at":stamp(now),
                            "preclose_sp":{k:str(v) for k,v in sp.items()} if status=="selling" and len(sp)==3 else {}}}
    if not out:raise ValueError("okooo market empty")
    return issue,out

def collect_public_pages():
    pages={}
    def get_public(game):
        try:return game,fetch_public(PUBLIC_PAGES[game])
        except Exception:return game,None
    with ThreadPoolExecutor(max_workers=5) as pool:
        for game,html in pool.map(get_public,MARKETS):
            if html:pages[game]=html
    return pages

def collect_official(old):
    try:
        txt=fetch(INDEX).decode("utf-8-sig").strip()
        issues=list(dict.fromkeys(x.strip() for x in txt.split(",") if re.fullmatch(r"\d{5}",x.strip())))[:2]
        if not issues:raise ValueError("no official issue number")
    except Exception as exc:
        print("Beidan official index unavailable:",type(exc).__name__)
        return None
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
    if not any(200 in sources[i] for i in issues):
        print("Beidan official markets unavailable")
        return None
    board,h,l=update(sources,issues,datetime.now(CST),old,os.environ.get("API_FOOTBALL_KEY"),clock=lambda:datetime.now(CST))
    adopt_public_locks(h)
    missing=[f"{i}/{g}" for i in issues for g in MARKETS if g not in sources[i]]
    if missing:
        board["has_errors"]=True;board["errors"]+=["部分玩法来源未返回："+",".join(missing)]
    board["source"]=SITE
    return board,h,l

def main():
    now=datetime.now(CST)
    old=read(DATA/"history.json",None)
    # Official Beijing Sports Lottery first. Public pages only if that source has no data.
    official=collect_official(old)
    if official:
        board,h,l=official
        save_north(board,h,l,datetime.now(CST))
        print("Beidan official", {k:board.get(k) for k in ("current_issue","current_count","on_sale","prediction_count","has_errors")})
        return
    pages=collect_public_pages()
    if 200 in pages:
        try:
            board,h,l=update_public(pages,datetime.now(CST),old,os.environ.get("API_FOOTBALL_KEY"))
            save_north(board,h,l,datetime.now(CST))
            print("Beidan", {k:board[k] for k in ("current_issue","current_count","on_sale","prediction_count","has_errors","errors")})
            return
        except Exception as exc:
            print("Beidan 500 markets unavailable:",type(exc).__name__)
    try:
        issue,rows=parse_okooo_handicap(fetch_okooo(),datetime.now(CST))
        board,h,l=update_public_rows({200:rows},issue,datetime.now(CST),old,os.environ.get("API_FOOTBALL_KEY"),OKOOO_PAGE)
        save_north(board,h,l,datetime.now(CST))
        print("Beidan", {k:board[k] for k in ("current_issue","current_count","on_sale","prediction_count","has_errors","errors")})
        return
    except Exception as exc:
        print("Beidan okooo unavailable:",type(exc).__name__)
    oldboard=read(DATA/"board.json",{})
    oldboard.update(has_errors=True,errors=["官方北单和公开盘口暂未返回，保留上一份场次"],checked_at=stamp(now))
    if oldboard.get("schema"):write(DATA/"board.json",oldboard)
    print("Beidan markets unavailable")

if __name__=="__main__":main()
