"""Private, explicit offline ledger of experimental cross-fixture observations.
No network, auto purchase, public publication or stake escalation. New locks
are write-once for each date+shape; no historical backfill. Caller must already
have lawful access to the raw input and place the SQLite file outside project.
"""
import json,sqlite3,os,math,hashlib
from pathlib import Path
from datetime import timedelta
from statistics import mean,stdev
from paper_combo import VERSION,STAKE,MIN_GAMES,when,MIN_TO_KICKOFF,MAX_QUOTE_AGE

def connect(path):
    p=Path(path).expanduser().resolve()
    project=Path(__file__).resolve().parent
    if p==project or project in p.parents:raise ValueError("private research ledger must not be inside the project")
    if p.suffix not in (".sqlite",".db"):raise ValueError("explicit SQLite path required")
    if not p.parent.is_dir():raise ValueError("create the authorized private folder first")
    old=os.umask(0o077)
    try:
        db=sqlite3.connect(p)
        db.execute("""CREATE TABLE IF NOT EXISTS locks(
        version TEXT NOT NULL, day TEXT NOT NULL, size INTEGER NOT NULL, kind TEXT NOT NULL,
        locked_at TEXT NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(version,day,size,kind))""")
        db.execute("""CREATE TABLE IF NOT EXISTS settlements(
        version TEXT NOT NULL, day TEXT NOT NULL, size INTEGER NOT NULL, kind TEXT NOT NULL,
        settled_at TEXT NOT NULL, status TEXT NOT NULL, net REAL,
        PRIMARY KEY(version,day,size,kind))""")
        db.execute("""CREATE TABLE IF NOT EXISTS leg_replays(
        version TEXT, day TEXT, size INTEGER, kind TEXT, fixture_id TEXT, route TEXT, hit INTEGER,
        PRIMARY KEY(version,day,size,kind,fixture_id))""")
        db.execute("""CREATE TABLE IF NOT EXISTS observation_revisions(
        version TEXT NOT NULL, day TEXT NOT NULL, size INTEGER NOT NULL, kind TEXT NOT NULL,
        digest TEXT NOT NULL, observed_at TEXT NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(version,day,size,kind,digest))""")
        db.commit()
        os.chmod(p,0o600)
        return db
    finally:os.umask(old)

def lock_report(db,report,now):
    if report.get("version")!=VERSION or report.get("state")!="research_only":return 0
    at=when(report.get("at"))
    if at is None or at>now or now-at>timedelta(minutes=5):return 0
    count=0
    for g in report.get("groups",[]):
        legs=g.get("legs",[]);size=g.get("size")
        if size not in (2,3,4,5) or len(legs)!=size or len({l.get("fixture_id")for l in legs})!=size:continue
        if g.get("stake")!=STAKE or g.get("kind") not in ("uniform","mixed") or g.get("research_only") is not True:continue
        if any(when(l.get("cutoff")) is None or when(l["cutoff"])-now<MIN_TO_KICKOFF or
               when(l.get("at")) is None or not(when(l["at"])<=now and now-when(l["at"])<=MAX_QUOTE_AGE) for l in legs):continue
        # Append new input revisions, but preserve the first strategy lock unchanged.
        # Repeated scans with identical selections/input fingerprints do not inflate samples.
        fingerprint=hashlib.sha256(json.dumps([(l.get("fixture_id"),l.get("input_revision"),l.get("market"),
             l.get("selections"),l.get("selected_prices")) for l in legs],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        payload=json.dumps(g,ensure_ascii=False,sort_keys=True)
        db.execute("INSERT OR IGNORE INTO observation_revisions VALUES(?,?,?,?,?,?,?)",
            (VERSION,g["day"],size,g["kind"],fingerprint,now.isoformat(),payload))
        c=db.execute("INSERT OR IGNORE INTO locks VALUES(?,?,?,?,?,?)",
            (VERSION,g["day"],size,g["kind"],now.isoformat(),json.dumps(g,ensure_ascii=False,sort_keys=True)))
        count+=c.rowcount
    db.commit()
    return count

def outcome_label(m,h,a,line):
    if m=="had":return "主胜" if h>a else "平" if h==a else "客胜"
    if m=="hhad":
        return "让胜" if h+line>a else "让平" if h+line==a else "让负"
    if m=="ttg":return f"{h+a}球" if h+a<7 else "7+球"
    if m=="crs":
        # Full-time score only; selected exact score labels, not invented buckets.
        return f"{h}:{a}"
    return None

def settle(db,results,now):
    """results mapping only authoritative, locally supplied FT/void records,
    keyed by immutable fixture id; result timestamp must follow kickoff."""
    settled=0
    for version,day,size,kind,locked_at,payload in db.execute("""SELECT version,day,size,kind,locked_at,payload FROM locks
        WHERE NOT EXISTS (SELECT 1 FROM settlements s WHERE s.version=locks.version AND s.day=locks.day AND s.size=locks.size AND s.kind=locks.kind)""").fetchall():
        group=json.loads(payload);gross=1.;valid=True;void=False;leg_hits=[]
        for l in group["legs"]:
            r=results.get(l["fixture_id"],{});done=when(r.get("confirmed_at"))
            kickoff=when(l["kickoff"])
            if done is None or done<=kickoff or done>now or r.get("status") not in ("FT","void"):valid=False;break
            if r["status"]=="void":void=True;continue
            h,a=r.get("home_goals"),r.get("away_goals")
            if type(h) is not int or type(a) is not int or h<0 or a<0:valid=False;break
            label=outcome_label(l["market"],h,a,l.get("line"))
            picks=l["selections"];odds=l["selected_prices"]
            # Equal stake per expanded outcome. No new prices after the locked forecast.
            hit=int(label in picks);leg_hits.append((l["fixture_id"],l.get("route","未分类"),hit))
            gross*=odds[picks.index(label)]/len(picks) if hit else 0
        if valid:
            # Keep void-containing groups out of experimental accuracy/ROI rather than
            # assuming merchant settlement rules, which may differ by product.
            db.execute("INSERT OR IGNORE INTO settlements VALUES(?,?,?,?,?,?,?)",
                (version,day,size,kind,now.isoformat(),"void" if void else "settled",None if void else round(STAKE*(gross-1),2)))
            if not void:
                db.executemany("INSERT OR IGNORE INTO leg_replays VALUES(?,?,?,?,?,?,?)",
                    [(version,day,size,kind,uid,route,hit) for uid,route,hit in leg_hits])
            settled+=1
    db.commit()
    return settled

def summary(db):
    """Distinct-match count, group-level ROI, chronological maximum drawdown.
    This is an audit, not a claim of a profitable strategy or an activation gate.
    """
    by={}
    for ver,day,size,kind,raw,net in db.execute("""SELECT l.version,l.day,l.size,l.kind,l.payload,s.net FROM locks l
          JOIN settlements s ON l.version=s.version AND l.day=s.day AND l.size=s.size AND l.kind=s.kind
          WHERE s.status='settled' ORDER BY l.day,l.version,l.size,l.kind"""):
        payload=json.loads(raw);cohort="featured" if payload.get("featured") else "other"
        key=f"{ver}:{size}:{kind}:{cohort}";value=by.setdefault(key,{"ids":set(),"profits":[],"routes":{},"size":size,"kind":kind,"cohort":cohort})
        ids={l["fixture_id"]for l in payload["legs"]}
        if value["ids"]&ids:continue
        value["ids"].update(ids);value["profits"].append(net)
        for route,hit in db.execute("SELECT route,hit FROM leg_replays WHERE version=? AND day=? AND size=? AND kind=?",(ver,day,size,kind)):
            if route not in ("A","B","C","D"):continue
            a=value["routes"].setdefault(route,{"count":0,"hit":0});a["count"]+=1;a["hit"]+=hit
    result={}
    for k,v in by.items():
        a=v["profits"];n=len(a);cum=peak=dd=0.
        for net in a:
            cum+=net;peak=max(peak,cum);dd=max(dd,peak-cum)
        roi=mean(a)/STAKE
        # Approximate group-level normal interval, one group per day per strategy;
        # descriptive only; prospective holdout and calibrated uncertainty still needed.
        lower=roi-1.96*stdev(a)/math.sqrt(n)/STAKE if n>1 else None
        result[k]={"independent_fixtures":len(v["ids"]),"independent_groups":n,"group_hits":sum(v>-STAKE for v in a),"profitable_groups":sum(v>0 for v in a),
            "stake":round(n*STAKE,2),"net":round(sum(a),2),"roi_pct":round(roi*100,2),
            "descriptive_lower_roi_pct":round(lower*100,2) if lower is not None else None,
            "drawdown":round(dd,2),"research_only":True,
            "minimum_sample_met":len(v["ids"])>=MIN_GAMES}
    return result

def read_private_aggregate(path):
    if not path:return {}
    p=Path(path).expanduser().resolve();project=Path(__file__).resolve().parent
    if project in p.parents or not p.is_file():return {}
    try:
        with sqlite3.connect(p.as_uri()+"?mode=ro",uri=True) as db:return summary(db)
    except (sqlite3.Error,OSError,ValueError):return {}

def main():
    """Manual private workflow. Caller attests inputs have lawful use rights.
    No default destination, no API calls, no publication.
    """
    import argparse
    from datetime import datetime
    from paper_combo import CST,report
    cli=argparse.ArgumentParser(description="MatchPredict private paper-combo observations (JC only)")
    cli.add_argument("--db",required=True,type=Path,help="Explicit private local/cloud SQLite outside project")
    cli.add_argument("--authorized-input",action="store_true",help="Confirm lawful private use of supplied local data")
    sub=cli.add_subparsers(dest="action",required=True)
    lock=sub.add_parser("lock");lock.add_argument("--board",type=Path,required=True)
    close=sub.add_parser("settle");close.add_argument("--results",type=Path,required=True)
    sub.add_parser("summary")
    args=cli.parse_args()
    if args.action!="summary" and not args.authorized_input:cli.error("lawfully acquired private input is required")
    now=datetime.now(CST)
    with connect(args.db) as db:
        if args.action=="lock":
            board=json.loads(args.board.read_text())
            ans={"new_observation_locks":lock_report(db,report(board,now),now),"summary":summary(db)}
        elif args.action=="settle":
            results=json.loads(args.results.read_text())
            ans={"new_settlements":settle(db,results,now),"summary":summary(db)}
        else:ans=summary(db)
        print(json.dumps(ans,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
