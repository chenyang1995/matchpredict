"""Fresh official pre-sale evidence: never represent a stale quote as current."""
from datetime import datetime,timedelta
from collections import Counter
import math,re
from research_epoch import EPOCH,EPOCH_AT,CST,START,META
QUOTE_MAX_AGE=timedelta(minutes=15)
def strict_time(s):
    if not isinstance(s,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?',s):return None
    try:
        x=datetime.fromisoformat(s.replace('Z','+00:00'))
        return x.astimezone(CST) if x.tzinfo else x.replace(tzinfo=CST)
    except (ValueError,OverflowError):return None
def _price(x):return type(x) in (int,float) and math.isfinite(x) and x>1
def fresh_sale(row,now):
    if not isinstance(row,dict) or row.get('sale_verified') is not True or not row.get('official_match_id') or row.get('started') or row.get('result') or row.get('void'):return False
    if any(row.get(k)!=v for k,v in META.items()):return False
    quote,listed,kick,cut=(strict_time(row.get(k)) for k in ('quote_at','sale_source_at','kickoff','cutoff'))
    if not all((quote,listed,kick,cut)) or not isinstance(now,datetime) or now.tzinfo is None:return False
    if not (START<=min(quote,listed)<=max(quote,listed)<=now<cut<=kick and now-min(quote,listed)<=QUOTE_MAX_AGE):return False
    odds=row.get('odds') or {}
    return all(_price(odds.get(k)) for k in ('home','draw','away'))
def forecast_ready(row,now):
    if not fresh_sale(row,now) or row.get('forecast_version')!=150 or not row.get('forecast_revision'):return False
    if 'external_quote_audit' in row:
        from external_quote_audit import ready
        if not ready(row.get('external_quote_audit'),now):return False
    at=strict_time(row.get('forecast_at'));cut=strict_time(row.get('cutoff'))
    return bool(at and START<=at<=now<cut and now-at<=QUOTE_MAX_AGE)
def lock_meta(row,now):
    if not forecast_ready(row,now):return {}
    return {**META,**{k:row.get(k) for k in ('api_fixture_id','official_match_id','home','away','match_no','kickoff','cutoff','quote_at','sale_source_at','forecast_at','forecast_version','forecast_revision','sale_verified')},'locked_at':now.astimezone(CST).isoformat(timespec='seconds')}
def valid_lock(row):
    if not isinstance(row,dict) or any(row.get(k)!=v for k,v in META.items()) or row.get('sale_verified') is not True or not row.get('official_match_id'):return False
    lock,quote,sale,at,cut,kick=(strict_time(row.get(k)) for k in ('locked_at','quote_at','sale_source_at','forecast_at','cutoff','kickoff'))
    return bool(all((lock,quote,sale,at,cut,kick)) and START<=min(quote,sale,at)<=max(quote,sale,at)<=lock<cut<=kick and lock-min(quote,sale,at)<=QUOTE_MAX_AGE and row.get('forecast_version')==150 and row.get('forecast_revision'))
def reachable_open_rows(lottery,source,now):
    """Keep each currently quoted sale row. Official confirmation can arrive later."""
    if source.get('ok') is not True or source.get('cached') or not source.get('fetched_at'):return []
    counts=Counter((r.get('kickoff'),r.get('match_no')) for r in lottery)
    rows=[]
    for src in lottery:
        ident=(src.get('kickoff'),src.get('match_no'))
        odds=src.get('odds') or {}
        match_id=str(src.get('fixture_id') or '').strip()
        if counts[ident]!=1 or not match_id or not all(_price(odds.get(k)) for k in ('home','draw','away')):continue
        row={**src,**META,'sale_verified':True,'official_match_id':match_id,'quote_at':source['fetched_at'],
             'sale_source_at':source['fetched_at'],'single':src.get('single') is True,'combo_allowed':True,
             'odds':{k:odds.get(k) for k in ('home','draw','away','handicap_home','handicap_draw','handicap_away')}}
        if fresh_sale(row,now):rows.append(row)
    return rows
def merge_open_rows(official,reachable):
    merged={(r.get('kickoff'),r.get('match_no')):r for r in reachable}
    for row in official:
        merged[(row.get('kickoff'),row.get('match_no'))]=row
    return list(merged.values())
def verified_open_rows(lottery,pools,source,now):
    """Match independent fresh sale/closing-time list with official HAD pool identity."""
    if source.get('ok') is not True or source.get('cached') or not source.get('fetched_at'):return [],{}
    def k(r):return r.get('kickoff'),r.get('match_no')
    def same(a,b):
        return all(a.get(x) and b.get(x) and str(a[x]).strip()==str(b[x]).strip() for x in ('home','away'))
    def pool_fresh(r):
        t=strict_time(r.get('source_at'))
        return bool(t and START<=t<=now and now-t<=QUOTE_MAX_AGE and r.get('pool_selling') is True)
    from goals import price
    orig=Counter(k(r) for r in lottery);had=Counter(k(r) for r in pools.get('had',[]))
    official={k(r):r for r in pools.get('had',[])};active=[];allow={}
    for src in lottery:
        ident=k(src);f=official.get(ident)
        if orig[ident]!=1 or had[ident]!=1 or not f or not same(src,f) or not f.get('match_id') or not pool_fresh(f):continue
        row={**src,**META,'sale_verified':True,'official_match_id':str(f['match_id']),'quote_at':f['source_at'],'sale_source_at':source['fetched_at'],
             'single':f.get('pool_single') is True,'combo_allowed':f.get('pool_combo') is True}
        row['odds']={name:price((f.get('had') or {}).get(name[0])) for name in ('home','draw','away')}
        row['odds'].update({'handicap_'+name:None for name in ('home','draw','away')});row['handicap']=''
        if not fresh_sale(row,now):continue
        active.append(row);allow[ident]=row
    safe={}
    for market,items in pools.items():
        counts=Counter(k(r) for r in items)
        safe[market]=[r for r in items if counts[k(r)]==1 and k(r) in allow and str(r.get('match_id'))==allow[k(r)]['official_match_id'] and same(r,allow[k(r)]) and pool_fresh(r)]
    for f in safe.get('hhad',[]):
        row=allow[k(f)];raw=f.get('hhad') or {};row['handicap']=str(raw.get('goalLine') if raw.get('goalLine') is not None else '')
        row['odds'].update({'handicap_'+n:price(raw.get(n[0])) for n in ('home','draw','away')})
    return active,safe
