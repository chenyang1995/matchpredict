"""Internal derived API-Football prematch 1X2 comparison; no raw persistence."""
from collections import Counter
from datetime import timedelta
from math import isfinite
from statistics import median
from sale_fresh import fresh_sale,strict_time
from external_quote_audit import source_time,devig,MAX_AGE
SOURCE='api-football-prematch-1x2-v1'
SIDES=('home','draw','away')
# Known corporate groups; one vote per group, selecting by fixed name order, never prices.
# https://help.bet365.com/s/en/privacy-policy?prd=5 ; https://www.evokeplc.com/our-brands/
# https://www.fdjunited.com/activities/ ; https://www.entaingroup.com/about-entain/
# https://flutter.com/our-business/our-brands/betfair/ ; https://www.pinnacle.com/en/future/termsandconditions/anjouan
GROUPS=(('bet365',),('william hill','888sport'),('unibet',),('bwin','coral','ladbrokes','sportingbet'),('betfair','paddy power','sky bet'),('pinnacle',))
GROUP_BY={name:(i,j) for i,group in enumerate(GROUPS) for j,name in enumerate(group)}
def _ident(value):
    return str(int(value)) if type(value) is int and value>0 or isinstance(value,str) and value.isascii() and value.isdigit() and int(value)>0 else None
def _number(value):
    if type(value) not in (str,int,float):return None
    try:
        n=float(value)
        return n if isfinite(n) and n>1 else None
    except (ValueError,TypeError,OverflowError):return None
def _name(value):return ' '.join(value.casefold().strip().split()) if isinstance(value,str) else ''
def _instant(obj):
    return source_time(obj.get('date')) if isinstance(obj,dict) else None
def _timestamp_consistent(obj,t):
    if not isinstance(obj,dict) or t is None:return False
    v=obj.get('timestamp')
    return v is None or type(v) is int and v==int(t.timestamp())
def fixture_ok(match,fixture,now,alias):
    if not fresh_sale(match,now) or not isinstance(fixture,dict):return False
    f=fixture.get('fixture') or {};teams=fixture.get('teams') or {}
    if not isinstance(f,dict) or not isinstance(teams,dict):return False
    h=teams.get('home') or {};a=teams.get('away') or {};status=f.get('status') or {}
    if not all(isinstance(x,dict) for x in (h,a,status)):return False
    kick=strict_time(match.get('kickoff'));cut=strict_time(match.get('cutoff'));actual=_instant(f)
    return bool(kick and cut and actual and _ident(f.get('id')) and _ident(h.get('id')) and _ident(a.get('id')) and _ident(h.get('id'))!=_ident(a.get('id')) and actual==kick and _timestamp_consistent(f,actual) and now<cut<=actual and status.get('short')=='NS' and alias(match.get('home'),h.get('name')) and alias(match.get('away'),a.get('name')))
def _triple(book):
    bets=book.get('bets')
    if not isinstance(bets,list):return None
    markets=[b for b in bets if isinstance(b,dict) and _name(b.get('name')) in ('match winner','1x2') and (b.get('id') is None or _ident(b.get('id'))=='1')]
    if len(markets)!=1:return None
    vals=markets[0].get('values')
    if not isinstance(vals,list) or len(vals)!=3:return None
    out={}
    for q in vals:
        if not isinstance(q,dict):return None
        k=_name(q.get('value'));v=_number(q.get('odd'))
        if k not in SIDES or k in out or v is None:return None
        out[k]=v
    return out if set(out)==set(SIDES) else None
def summarize(books,source,at=None,now=None):
    raw=[devig([float(b[k]) for k in SIDES]) for b in (books or []) if isinstance(b,dict) and all(_number(b.get(k)) is not None for k in SIDES)]
    if len(raw)<2:return None
    m=[median(col) for col in zip(*raw)];z=sum(m)
    out={'schema':'external-direction-aggregate-v1','source':source,'source_count':len(raw),'probabilities':dict(zip(SIDES,[v/z for v in m])), 'spread':max(max(col)-min(col) for col in zip(*raw))}
    if at is not None and now is not None:out.update(provider_snapshot_at=at.isoformat(),snapshot_age_seconds=round((now-at).total_seconds()),timestamp_kind='provider_snapshot_update')
    return out
def adapt(match,fixture,payload,now,alias):
    if not fixture_ok(match,fixture,now,alias) or not isinstance(payload,dict) or payload.get('_status')!=200 or payload.get('errors'):return None,None
    f=fixture['fixture'];fid=_ident(f['id']);kick=strict_time(match['kickoff']);cut=strict_time(match['cutoff'])
    params=payload.get('parameters') or {}
    if not isinstance(params,dict) or ('fixture' in params and _ident(params['fixture'])!=fid):return None,None
    rows=payload.get('response')
    if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict):return None,None
    row=rows[0];identity=row.get('fixture') or {};stamp=source_time(row.get('update'))
    if not isinstance(identity,dict) or _ident(identity.get('id'))!=fid or _instant(identity)!=kick or not _timestamp_consistent(identity,kick) or not stamp or not timedelta(0)<=now-stamp<=MAX_AGE or stamp>=cut:return None,None
    provided=row.get('bookmakers')
    if not isinstance(provided,list):return None,None
    id_count=Counter(_ident(x.get('id')) for x in provided if isinstance(x,dict));name_count=Counter(_name(x.get('name')) for x in provided if isinstance(x,dict))
    candidates=[]
    for x in provided:
        if not isinstance(x,dict):continue
        key=_ident(x.get('id'));name=_name(x.get('name'));group=GROUP_BY.get(name)
        if not key or group is None or id_count[key]!=1 or name_count[name]!=1:continue
        triple=_triple(x)
        if triple:candidates.append((group,key,triple))
    picked={}
    for (group,order),key,vec in sorted(candidates,key=lambda v:(v[0],v[1])):picked.setdefault(group,vec)
    books=[picked[k] for k in sorted(picked)];summary=summarize(books,SOURCE,stamp,now)
    return ({'books':books},summary) if summary else (None,None)
