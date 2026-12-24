"""External market probability baseline for descriptive, prospective comparison only.

The official price and staking/selection logic are not inputs to the estimator.
Only eight or more distinctly verified operator quotes from the current
authorized, comparable pre-match observation qualify. No historical backfill,
no rank, no stake, no recommendations.
"""
from math import isfinite
from statistics import median
from external_quote_audit import ready,prices,devig
from sale_fresh import valid_lock,strict_time
from score_model_stats import identity,official_outcomes
import os

SCHEMA="external-only-consensus-v1"
KEYS=("home","draw","away")
LABELS=("主胜","平","客胜")
MIN_SOURCES=8

def consensus(audit,verified_books,now):
    if not ready(audit,now) or not isinstance(verified_books,dict):return None
    books=verified_books.get("books")
    if not isinstance(books,list) or len(books)<MIN_SOURCES or len(books)!=audit.get("source_count"):return None
    quotes=[prices({"odds":b}) for b in books if isinstance(b,dict)]
    if len(quotes)!=len(books) or any(q is None for q in quotes):return None
    vectors=[devig(q) for q in quotes]
    center=[median(col) for col in zip(*vectors)]
    total=sum(center)
    if not isfinite(total) or total<=0:return None
    prob=[v/total for v in center]
    return {"schema":SCHEMA,"method":"component_median_of_independently_devigged_external_1x2_then_normalize",
            "source_count":len(books),"probabilities":dict(zip(LABELS,prob)),
            "audit_checked_at":audit["checked_at"],"max_source_age_seconds":audit["max_age_seconds"],
            "max_source_skew_seconds":audit.get("max_skew_seconds")}

def archive(row,saved,now):
    # Existing public data authorization and private evidence authorization are
    # separate prerequisites; do not enable either flag from application code.
    if os.environ.get("MATCHPREDICT_PUBLIC_DATA_AUTHORIZED")!="true" or os.environ.get("MATCHPREDICT_EXTERNAL_ODDS_AUDIT_AUTHORIZED")!="true":return None
    if not valid_lock(saved) or not identity(saved):return None
    c=consensus(row.get("external_quote_audit"),row.get("book_odds"),now)
    if c is None:return None
    return {**c,"locked_at":saved["locked_at"],"official_match_id":saved["official_match_id"],
            "forecast_revision":saved["forecast_revision"],"cohort":"research_only"}

def archived_vector(row):
    a=row.get("external_consensus_research")
    if not isinstance(a,dict) or a.get("schema")!=SCHEMA or a.get("cohort")!="research_only":return None
    if not valid_lock(row) or a.get("locked_at")!=row.get("locked_at") or a.get("official_match_id")!=row.get("official_match_id") or a.get("forecast_revision")!=row.get("forecast_revision"):return None
    if not isinstance(a.get("source_count"),int) or a["source_count"]<MIN_SOURCES:return None
    audit=row.get("external_quote_audit")
    if not isinstance(audit,dict) or a["source_count"]!=audit.get("source_count") or a.get("audit_checked_at")!=audit.get("checked_at"):return None
    lock=strict_time(row["locked_at"])
    if not ready(audit,lock):return None
    v=a.get("probabilities")
    if not isinstance(v,dict) or set(v)!=set(LABELS):return None
    p=tuple(v[k] for k in LABELS)
    if not all(type(x) in (int,float) and isfinite(x) and 0<x<1 for x in p) or abs(sum(p)-1)>1e-8:return None
    return p

def summarize(history,now):
    from odds_bias_audit import archived_triplet,error_summary
    outcomes=official_outcomes(history,now);seen=set();pools={k:[] for k in ("external_only","independent","official_market","legacy_combined")}
    locked=0;settled=0;paired=0
    for row in history.get("sale",[]):
        p=archived_vector(row) if isinstance(row,dict) else None
        ident=identity(row)
        if p is None or not ident or ident[0] in seen:continue
        seen.add(ident[0]);locked+=1
        result=outcomes.get(ident)
        if not isinstance(result,tuple):continue
        settled+=1
        triple=archived_triplet(row)
        if triple is None:continue
        paired+=1;actual=0 if result[0]>result[1] else 1 if result[0]==result[1] else 2
        for k,v in zip(pools,(p,*triple)):pools[k].append((v,actual))
    return {"schema":SCHEMA,"status":"same_lock_comparison" if paired else "no_paired_settled_samples","minimum_independent_sources":MIN_SOURCES,
            "valid_locked_external_baselines":locked,"official_settled_external_baselines":settled,"paired_settled":paired,
            "paired_errors":{k:error_summary(v) for k,v in pools.items()},
            "official_price_used_in_external_estimator":False,"purpose":"research_only_no_automatic_selection"}
