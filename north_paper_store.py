"""Explicit North-only private SQLite ledger. No network/no transactions.
Separate from JC database: official final winning SP needed to settle a group.
Stored reference SP is NEVER used for actual settlement.
"""
import json,sqlite3,os,math
from pathlib import Path
from statistics import mean,stdev
from datetime import datetime,timedelta
from north_paper_combo import VERSION,UNIT,MIN_MATCHES,MARKETS,CST,when,MIN_CUTOFF,MAX_CURRENT_AGE,report
def connect(path):
    p=Path(path).expanduser().resolve()
    root=Path(__file__).resolve().parent
    if p==root or root in p.parents:raise ValueError("private North database outside project required")
    if p.suffix not in (".sqlite",".db") or not p.parent.is_dir():raise ValueError("explicit private SQLite file required")
    old=os.umask(0o077)
    try:
        db=sqlite3.connect(p)
        db.execute("CREATE TABLE IF NOT EXISTS north_locks(version TEXT, day TEXT, issue TEXT, market TEXT, size INTEGER, locked_at TEXT, payload TEXT, PRIMARY KEY(version,day,issue,market,size))")
        db.execute("CREATE TABLE IF NOT EXISTS north_settlements(version TEXT, day TEXT, issue TEXT, market TEXT, size INTEGER, status TEXT, net REAL, PRIMARY KEY(version,day,issue,market,size))")
        db.execute("CREATE TABLE IF NOT EXISTS north_leg_replays(version TEXT, day TEXT, issue TEXT, market TEXT, size INTEGER, fixture_id TEXT, route TEXT, hit INTEGER, PRIMARY KEY(version,day,issue,market,size,fixture_id))")
        db.commit();os.chmod(p,0o600)
        return db
    finally:os.umask(old)
def lock_report(db,r,now):
    if r.get("version")!=VERSION or r.get("state")!="research_only":return 0
    t=when(r.get("at"))
    if t is None or t>now or now-t>timedelta(minutes=5):return 0
    count=0
    for g in r.get("groups",[]):
        legs=g.get("legs",[]);n=g.get("size");m=g.get("market")
        if n not in (2,3) or len(legs)!=n or len({l.get("fixture_id")for l in legs})!=n:continue
        if m not in MARKETS or g.get("stake")!=UNIT or not g.get("floating_sp") or not g.get("research_only"):continue
        if any(l.get("market")!=m or l.get("day")!=g.get("day") or l.get("issue")!=g.get("issue") or
               when(l.get("cutoff")) is None or when(l["cutoff"])-now<MIN_CUTOFF or
               when(l.get("snapshot_at")) is None or not(when(l["snapshot_at"])<=now and now-when(l["snapshot_at"])<=MAX_CURRENT_AGE) for l in legs):continue
        c=db.execute("INSERT OR IGNORE INTO north_locks VALUES(?,?,?,?,?,?,?)",(VERSION,g["day"],g["issue"],m,n,now.isoformat(),json.dumps(g,ensure_ascii=False,sort_keys=True)))
        count+=c.rowcount
    db.commit();return count
def settle(db,official_results,now):
    """Caller supplies official confirmed market records with confirmed_at and
    final winning draw_sp. Unconfirmed, missing or post-result-derived locks
    are not settled or synthesized; void group excluded from experiment."""
    count=0
    rows=db.execute("""SELECT l.version,l.day,l.issue,l.market,l.size,l.payload FROM north_locks l WHERE NOT EXISTS
        (SELECT 1 FROM north_settlements s WHERE s.version=l.version AND s.day=l.day AND s.issue=l.issue AND s.market=l.market AND s.size=l.size)""").fetchall()
    for ver,day,issue,m,size,payload in rows:
        g=json.loads(payload);payout=.65;void=False;valid=True;leg_hits=[]
        for l in g["legs"]:
            r=official_results.get(l["fixture_id"],{})
            actual=(r.get("markets")or{}).get(m,{})
            at=when(actual.get("confirmed_at") or r.get("confirmed_at"));cutoff=when(l["cutoff"])
            if r.get("issue")!=issue or at is None or at<=cutoff or at>now or actual.get("status") not in ("settled","void"):valid=False;break
            if actual["status"]=="void":void=True;continue
            picks=l["selections"]
            try:sp=float(actual.get("draw_sp"))
            except (ValueError,TypeError):valid=False;break
            if not math.isfinite(sp) or sp<=0 or actual.get("winning") is None:valid=False;break
            hit=int(actual["winning"]in picks);leg_hits.append((l["fixture_id"],l.get("route","未分类"),hit))
            payout*=sp/len(picks) if hit else 0.
        if valid:
            db.execute("INSERT OR IGNORE INTO north_settlements VALUES(?,?,?,?,?,?,?)",(ver,day,issue,m,size,"void"if void else "settled",None if void else round(UNIT*(payout-1),2)))
            count+=1
    db.commit();return count
def summary(db):
    by={}
    for ver,day,issue,m,size,payload,net in db.execute("""SELECT l.version,l.day,l.issue,l.market,l.size,l.payload,s.net
      FROM north_locks l JOIN north_settlements s ON l.version=s.version AND l.day=s.day AND l.issue=s.issue
      AND l.market=s.market AND l.size=s.size WHERE s.status='settled' ORDER BY l.day,l.issue"""):
        g=json.loads(payload);cohort="featured" if g.get("featured") else "other"
        k=f"{ver}:{m}:{size}:{cohort}";x=by.setdefault(k,{"ids":set(),"profits":[],"routes":{},"market":m,"size":size,"cohort":cohort})
        ids={l["fixture_id"]for l in g["legs"]}
        if ids&x["ids"]:continue
        x["ids"].update(ids);x["profits"].append(net)
        for route,hit in db.execute("SELECT route,hit FROM north_leg_replays WHERE version=? AND day=? AND issue=? AND market=? AND size=?",(ver,day,issue,m,size)):
            if route not in ("A","B","C","D"):continue
            a=x["routes"].setdefault(route,{"count":0,"hit":0});a["count"]+=1;a["hit"]+=hit
    result={}
    for k,x in by.items():
        a=x["profits"];n=len(a);cum=peak=dd=0.
        for v in a:
            cum+=v;peak=max(peak,cum);dd=max(dd,peak-cum)
        roi=mean(a)/UNIT;lower=roi-1.96*stdev(a)/math.sqrt(n)/UNIT if n>1 else None
        result[k]={"market":x["market"],"size":x["size"],"cohort":x["cohort"],"route_hits":x["routes"],"independent_fixtures":len(x["ids"]),"independent_groups":n,"group_hits":sum(v>-UNIT for v in a),"profitable_groups":sum(v>0 for v in a),"net":round(sum(a),2),
                   "stake":n*UNIT,"roi_pct":round(roi*100,2),"drawdown":round(dd,2),
                   "descriptive_lower_roi_pct":round(lower*100,2)if lower is not None else None,
                   "minimum_sample_met":len(x["ids"])>=MIN_MATCHES,"research_only":True}
    return result
def read_private_aggregate(path):
    if not path:return {}
    p=Path(path).expanduser().resolve();project=Path(__file__).resolve().parent
    if project in p.parents or not p.is_file():return {}
    try:
        with sqlite3.connect(p.as_uri()+"?mode=ro",uri=True) as db:return summary(db)
    except (sqlite3.Error,OSError,ValueError):return {}

def main():
    import argparse,beidan
    cli=argparse.ArgumentParser(description="Private North SP paper-only observations")
    cli.add_argument("--db",required=True,type=Path);cli.add_argument("--authorized-input",action="store_true")
    sub=cli.add_subparsers(dest="action",required=True)
    a=sub.add_parser("lock");a.add_argument("--board",required=True,type=Path);a.add_argument("--history",required=True,type=Path)
    a=sub.add_parser("settle");a.add_argument("--results",required=True,type=Path)
    sub.add_parser("summary");args=cli.parse_args()
    if args.action!="summary" and not args.authorized_input:cli.error("lawful authorized private input required")
    now=datetime.now(CST)
    with connect(args.db) as db:
        if args.action=="lock":
            r=report(json.loads(args.board.read_text()),json.loads(args.history.read_text()),now,beidan.OPTIONS,beidan.model_distributions)
            ans={"new_locks":lock_report(db,r,now),"summary":summary(db)}
        elif args.action=="settle":ans={"new_settlements":settle(db,json.loads(args.results.read_text()),now),"summary":summary(db)}
        else:ans=summary(db)
        print(json.dumps(ans,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
