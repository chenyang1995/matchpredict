"""Descriptive independence audit; no rankings, betting decisions, or live output."""
from copy import deepcopy
from collections import Counter
from datetime import datetime
from math import isfinite
from pathlib import Path
import json
import comparison
from odds_bias_audit import describe

KINDS=("had_offered","handicap_without_had","other_market_only","not_offered","unknown")

def quote_perturbation_test():
    # Fixed fictional football information and fixed external prices. Only the
    # official current and opening quote are swapped. No real event or prediction.
    base=[.40,.30,.30]
    profiles=[dict(confirmed=True,xg=1.40,goals=1.15,form=.15,rest=5),dict(confirmed=True,xg=1.20,goals=1.2,form=.08,rest=5)]
    row={"_needs":{"home":"none","away":"none"},"_harsh":False,
         "book_odds":{"books":[{"home":2.4,"draw":3.2,"away":3.0} for _ in range(8)]}}
    prices=[(1.25,5.0,9.0),(2.5,3.2,2.7),(9.0,5.0,1.25)]
    results=[]
    for price in prices:
        r=deepcopy(row);r["odds"]=dict(zip(comparison.PRICES,price))
        r["_opening"]=dict(zip(comparison.PRICES,(2.5,3.2,2.7)))
        v=comparison.forecast(base,r,profiles)["prob"]
        # Remove all market fields, not only the current official quote.
        pure=comparison.forecast(base,{"_needs":r["_needs"],"_harsh":r["_harsh"]},profiles)["prob"]
        legacy=[.2*a+.8*b for a,b in zip(base,comparison.market(r["odds"]))]
        results.append((v,pure,legacy))
    def delta(vs):
        return round(100*max(max(s)-min(s) for s in zip(*vs)),6)
    return {"test":"synthetic price perturbation only (not predictive accuracy)",
            "scenarios":len(results),
            "legacy_max_probability_shift_pp":delta([v[2] for v in results]),
            "current_external_only_max_probability_shift_pp":delta([v[0] for v in results]),
            "market_removed_max_probability_shift_pp":delta([v[1] for v in results])}

def classify_pool(r):
    """Unknown is not equivalent to absence; a complete verified sale roster is required."""
    if not isinstance(r,dict) or r.get("roster_complete") is not True or r.get("pre_kickoff_verified") is not True:
        return "unknown"
    had,hhad,other=(r.get(k) for k in ("had_offered","hhad_offered","other_market_offered"))
    if not all(type(x) is bool for x in (had,hhad,other)):
        return "unknown"
    if had:return "had_offered"
    if hhad:return "handicap_without_had"
    if other:return "other_market_only"
    return "not_offered"

def roster_counts(rows):
    """Counts only; no conclusions from an incomplete cohort."""
    categories=Counter(classify_pool(r) for r in rows)
    return {key:categories[key] for key in KINDS}

def report(history,training,reference):
    existing=describe(history,league_results=training)
    rows=reference.get("rows",[])
    def extent(key):
        v=[r.get("reference",{}).get(key) for r in rows]
        v=[x for x in v if type(x) in (float,int) and isfinite(x)]
        return [min(v),max(v)] if v else None
    def price_extent(key):
        v=[r.get("reference",{}).get("price_comparison",{}).get(key) for r in rows]
        v=[x for x in v if type(x) in (float,int) and isfinite(x)]
        return [min(v),max(v)] if v else None
    return {"synthetic":quote_perturbation_test(),"structural":{"seven_market_weight":comparison.WEIGHTS["市场"],
              "legacy_blend_market_weight":.8,"agreement_score_points":15,"verified_quote_stability_score_points":0,
              "independence_gate":"verified external market vectors only; official prices retained as settlement and audit comparison; complete cohort currently unavailable"},
            "existing_locked_counts":existing["counts"],"paired_errors":existing["same_lock_paired_errors"],
            "external_baseline":existing["external_consensus_research"],
            "selection_bias":{**existing["selection_bias"],"category_counts":roster_counts([]),
                "planned_categories":list(KINDS),
                "comparison_unit":"same league, season, comparable prematch time; only confirmed and complete issuance observations"},
            "price_snapshot":{"fixtures":len(rows),"official_as_of":reference.get("official_quote_at"),"external_as_of":reference.get("api_quote_at"),
             "official_overround_range_pct":extent("snapshot_overround"),"external_median_overround_range_pct":extent("external_overround"),
             "max_devig_probability_gap_range_pp":extent("max_gap_pp"),"official_return_index_range_pct":price_extent("official_return_index_percent"),
             "external_return_index_range_pct":price_extent("external_return_index_from_median_percent"),
             "interpretation":"Descriptive price snapshot; not matched to kickoff time, no proof of causation or manipulation."},
            "production_modified":False,"valid_future_performance_conclusion":False}

if __name__=="__main__":
    data=Path(__file__).resolve().parent/"data"
    def load(name):return json.loads((data/name).read_text(encoding="utf-8"))
    print(json.dumps(report(load("history.json"),load("league_results.json"),load("market_reference.json")),ensure_ascii=False,indent=2))
