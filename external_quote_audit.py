"""Read-only pre-match 1X2 comparability gate, never a price manipulation detector.

No network. An authorized adapter must supply explicit provider quote timestamps
and verified independent operator IDs, not the time a page was fetched.
"""
from datetime import datetime,timedelta
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from math import isfinite
from statistics import median
import json,os
from sale_fresh import fresh_sale,strict_time

SIDES=("home","draw","away")
MAX_AGE=timedelta(hours=48)
# Sources update on independent schedules; record the difference, do not require simultaneous quotes.
DIFF_LIMIT_PP=15.0 # conservative descriptive quality threshold; not a betting rule
SCHEMA="v150-external-quote-audit-v1"

def source_time(value):
    if not isinstance(value,str):return None
    try:
        t=datetime.fromisoformat(value.replace('Z','+00:00'))
        return t if t.tzinfo and t.utcoffset() is not None else None
    except (ValueError,TypeError):return None

def valid_url(value,official=False):
    try:
        u=urlsplit(value)
        return bool(u.scheme=='https' and u.hostname and not u.username and not u.password and u.port in (None,443) and (not official or u.hostname in ('sporttery.cn','www.sporttery.cn','webapi.sporttery.cn')))
    except (ValueError,TypeError,AttributeError):return False

def prices(row):
    q=row.get('odds') if isinstance(row,dict) else None
    if not isinstance(q,dict):return None
    v=tuple(q.get(k) for k in SIDES)
    return v if all(type(x) in (int,float) and isfinite(x) and x>1 for x in v) else None

def price_comparison(official,external):
    """Overround and theoretical inverse-sum indices, not actual payout or probabilities."""
    def overround(values):return (sum(1/v for v in values)-1)*100
    own=overround(official);other=median(overround(v) for v in external)
    return {"official_overround_percent":round(own,3),"external_median_overround_percent":round(other,3),
            "overround_gap_pp":round(own-other,3),
            "official_return_index_percent":round(100/(1+own/100),3),
            "external_return_index_from_median_percent":round(100/(1+other/100),3)}

def devig(values):
    inv=[1/v for v in values];total=sum(inv)
    return [x/total for x in inv]

def load_authorized():
    """Read only an explicitly authorized file outside the served repository."""
    if os.environ.get('MATCHPREDICT_PUBLIC_DATA_AUTHORIZED')!='true' or os.environ.get('MATCHPREDICT_EXTERNAL_ODDS_AUDIT_AUTHORIZED')!='true':return []
    location=os.environ.get('MATCHPREDICT_EXTERNAL_ODDS_AUDIT_FILE')
    if not location:return []
    root=Path(__file__).resolve().parent;path=Path(location).expanduser().resolve()
    if path==root or root in path.parents:return []
    try:
        doc=json.loads(path.read_text(encoding='utf-8'))
        rows=doc.get('records') if isinstance(doc,dict) and doc.get('schema')==SCHEMA else None
        return rows if isinstance(rows,list) else []
    except (OSError,ValueError):return []

def verified_external_books(match,fixture,records,now):
    """Verify the external direction inputs independently of the official SP.

    Preserve the same authorized-record and independent-operator provenance contract.
    Official price comparison is a separate audit; no comparison result supplies a probability.
    """
    if not isinstance(match,dict) or not isinstance(fixture,dict) or not isinstance(records,list):return None
    f=fixture.get("fixture") or {};teams=fixture.get("teams") or {}
    fid=f.get("id");home=(teams.get("home") or {}).get("id");away=(teams.get("away") or {}).get("id")
    kick=strict_time(match.get("kickoff"));cut=strict_time(match.get("cutoff"))
    if not all((match.get("official_match_id"),fid,home,away,kick,cut)) or home==away or now>=cut or (f.get("status")or{}).get("short")!="NS":return None
    matches=[r for r in records if isinstance(r,dict) and str(r.get("official_match_id"))==str(match.get("official_match_id")) and str(r.get("api_fixture_id"))==str(fid)
      and str(r.get("home_team_id"))==str(home) and str(r.get("away_team_id"))==str(away) and source_time(r.get("kickoff_at"))==kick]
    if len(matches)!=1:return None
    raw=matches[0].get("external_quotes")
    if not isinstance(raw,list):return None
    eligible=[];seen=Counter();groups=Counter()
    for q in raw:
        if not isinstance(q,dict):continue
        book=q.get("bookmaker_id");operator=q.get("independent_operator_id")
        if not isinstance(book,str) or not book.strip() or not isinstance(operator,str) or not operator.strip():continue
        seen[book]+=1;groups[operator]+=1
        if q.get("market")!="1X2" or q.get("phase")!="prematch" or q.get("timestamp_kind") not in ("provider_quote_update","provider_snapshot_update") or not valid_url(q.get("source_url")) or str(q.get("api_fixture_id"))!=str(fid):continue
        t=source_time(q.get("source_at"));v=prices(q)
        if t is not None and v is not None and timedelta(0)<=now-t<=MAX_AGE and t<cut:
            eligible.append((book,operator,v))
    vectors=[dict(zip(SIDES,v)) for book,operator,v in eligible if seen[book]==1 and groups[operator]==1]
    return {"books":vectors} if len(vectors)>=2 else None


def evaluate(match,fixture,records,now):
    """Return a public-safe aggregate and internal comparable book vectors.

    Adapter-supplied records must bind official fixture ID, provider fixture ID,
    kickoff and both team IDs to the exact current official quoted prices. Source
    timestamps and independence are an explicit authorized provenance contract,
    not inferred from fetch time, names, or the provider's overall response.
    """
    out={'schema':SCHEMA,'status':'pending','label':'报价待核验','checked_at':now.isoformat(),'eligible':False,
         'source_count':0,'max_age_seconds':None,'max_skew_seconds':None,'max_absolute_difference_pp':None,
         'mean_absolute_difference_pp':None,'external_spread_max_pp':None,'comparison_limit_pp':DIFF_LIMIT_PP,'reason':'缺少经授权的赛前可比报价'}
    if not fresh_sale(match,now) or not isinstance(fixture,dict) or not isinstance(records,list):return out,None
    f=fixture.get('fixture') or {};teams=fixture.get('teams') or {}
    fid=f.get('id');home=(teams.get('home') or {}).get('id');away=(teams.get('away') or {}).get('id')
    kick=strict_time(match.get('kickoff'));cut=strict_time(match.get('cutoff'));received=strict_time(match.get('quote_at'))
    if not all((fid,home,away,kick,cut,received)) or home==away or (f.get('status')or{}).get('short')!='NS':return out,None
    matches=[r for r in records if isinstance(r,dict) and str(r.get('official_match_id'))==str(match.get('official_match_id')) and str(r.get('api_fixture_id'))==str(fid)
             and str(r.get('home_team_id'))==str(home) and str(r.get('away_team_id'))==str(away) and source_time(r.get('kickoff_at'))==kick]
    if len(matches)!=1:return out,None
    record=matches[0]
    def quote(q,official=False):
        if not isinstance(q,dict) or q.get('market')!='1X2' or q.get('phase')!='prematch' or q.get('timestamp_kind') not in (('provider_quote_update',) if official else ('provider_quote_update','provider_snapshot_update')) or not valid_url(q.get('source_url'),official):return None
        if str(q.get('official_match_id') if official else q.get('api_fixture_id'))!=str(match.get('official_match_id') if official else fid):return None
        t=source_time(q.get('source_at'));v=prices(q)
        if t is None or v is None or not timedelta(0)<=now-t<=MAX_AGE or t>=cut:return None
        return t,v
    official=quote(record.get('official_quote'),True)
    if not official or official[1]!=prices(match) or official[0]>received:return out,None
    raw=record.get('external_quotes')
    if not isinstance(raw,list):return out,None
    eligible=[];seen=Counter();groups=Counter()
    for q in raw:
        if not isinstance(q,dict):continue
        bookmaker=q.get('bookmaker_id');operator=q.get('independent_operator_id')
        if not isinstance(bookmaker,str) or not bookmaker.strip() or not isinstance(operator,str) or not operator.strip():continue
        seen[bookmaker]+=1;groups[operator]+=1
        item=quote(q)
        if item:eligible.append((bookmaker,operator,item))
    # Duplicate IDs/ownership groups are not independent evidence.
    eligible=[(name,group,item) for name,group,item in eligible if seen[name]==1 and groups[group]==1]
    out['source_count']=len(eligible)
    if len(eligible)<2:return out,None
    times=[official[0]]+[item[0] for _,_,item in eligible]
    skew=(max(times)-min(times)).total_seconds()
    age=(now-min(times)).total_seconds()
    out.update(max_age_seconds=age,max_skew_seconds=skew)
    ref=devig(official[1]);vectors=[devig(item[1]) for _,_,item in eligible]
    diffs=[abs(a-b)*100 for vec in vectors for a,b in zip(ref,vec)]
    max_delta=max(diffs);mean_delta=sum(diffs)/len(diffs)
    spread=max((max(col)-min(col))*100 for col in zip(*vectors))
    out.update(max_absolute_difference_pp=round(max_delta,3),mean_absolute_difference_pp=round(mean_delta,3),external_spread_max_pp=round(spread,3),price_comparison=price_comparison(official[1],[item[1] for _,_,item in eligible]))
    if max(max_delta,spread)>=DIFF_LIMIT_PP:
        out.update(status='review',label='价格差异需核验',reason='同一玩法去水概率存在明显差异；不证明操控或异常定价')
        return out,None
    out.update(status='comparable',label='报价可比性已核验',eligible=True,reason='赛前分别获取的来源、玩法和报价时间已核对；时间差只记录，不证明预测优势')
    # Internal-only values; no provider names or quotes in the public aggregate.
    return out,{'books':[dict(zip(SIDES,item[1])) for _,_,item in eligible]}


def ready(audit,now):
    if not isinstance(audit,dict) or audit.get('schema')!=SCHEMA or audit.get('eligible') is not True or audit.get('status')!='comparable' or type(audit.get('source_count')) is not int or audit['source_count']<2:return False
    checked=source_time(audit.get('checked_at'));age=audit.get('max_age_seconds')
    return bool(checked and type(age)in (int,float) and isfinite(age) and age>=0 and timedelta(0)<=now-checked and now-checked+timedelta(seconds=age)<=MAX_AGE)
