"""Offline descriptive audit. No recommendations, stake, returns, networking or writes.

Only explicit V150 pre-sale locks and same-identity confirmed official results are used.
Each odds band describes all three outcomes, not a strategy-selected side.
The three outcomes of one fixture are dependent; fixture counts are also shown.
"""
from collections import Counter, defaultdict
from datetime import datetime
from math import isfinite, log
from pathlib import Path
import json

from research_epoch import CST
from sale_fresh import valid_lock, strict_time
from score_model_stats import identity, official_outcomes

LABELS = ("主胜", "平", "客胜")
SIDES = ("home", "draw", "away")
BANDS = (1.0, 1.5, 2.0, 3.0, 5.0, float("inf"))
BAND_NAMES = ("1.00–<1.50", "1.50–<2.00", "2.00–<3.00", "3.00–<5.00", "≥5.00")


def dependency_notes():
    """Document observed code pathways, not the measured effect of market features."""
    return {"status":"structural_overlap_observed_effect_unmeasured",
            "paths":[
                {"id":"seven_dimension_market_component","file":"comparison.py","function":"forecast","input":"official odds; opening odds; other prices","shared_market_information":True},
                {"id":"combined_probability_score","file":"pipeline.py","function":"main","input":"seven-dimensional combined probability includes the same market component","shared_market_information":True},
                {"id":"market_agreement_score_and_gate","file":"pipeline.py","function":"main","input":"combined direction compared to official market direction","shared_market_information":True},
                {"id":"observed_price_movement_score_and_gate","file":"pipeline.py","function":"move_label","input":"current quote versus previous quotes; opening also used in market component","shared_market_information":True}],
            "independent_evidence_count":None,
            "reason":"Shared market inputs must not be treated as independent corroboration. No attribution or weight assessment is possible from the current locked cohort.",
            "stability_rule":{"version":"verified-quote-movement-v2","distinct_snapshots_required":3,
                              "last_comparison_max_age_minutes":60,"first_change_absolute_threshold":0.08,
                              "recent_change_absolute_threshold":0.05,"price_level_alone_proves_stability":False}}


def quotes(row):
    odds = row.get("odds")
    if not isinstance(odds, dict):return None
    values = [odds.get(k) for k in SIDES]
    return tuple(values) if all(type(v) in (float, int) and isfinite(v) and v > 1 for v in values) else None


def probability(raw):
    """Accept a complete explicit vector only; never derive independent probability from prices."""
    if not isinstance(raw, dict) or any(k not in raw for k in LABELS):return None
    values = [raw[k] for k in LABELS]
    if not all(type(v) in (float, int) and isfinite(v) and 0 <= v <= 100 for v in values):return None
    total = sum(values)
    if abs(total - 100) > .2:return None
    return tuple(v / total for v in values)


def signature(row):
    """Require the same fixture, quoted prices, coherent revision and explicit locked time."""
    ident = identity(row)
    odds = quotes(row)
    if not ident or not odds or not valid_lock(row) or not isinstance(row.get("forecast_revision"),str):return None
    return (ident, odds, strict_time(row.get("quote_at")), strict_time(row.get("forecast_at")),
            strict_time(row.get("locked_at")), row.get("forecast_revision"))


def archived_triplet(row):
    """Read only the three explicit vectors captured atomically with the sale lock."""
    mark=row.get("probability_archive")
    if not isinstance(mark,dict) or mark.get("schema")!="v150-public-three-vectors-v1" or mark.get("unit")!="integer_percent":return None
    fields=("official_match_id","api_fixture_id","quote_at","sale_source_at","forecast_at","forecast_version","forecast_revision","locked_at","research_epoch","epoch_started_at")
    if any(mark.get(k)!=row.get(k) for k in fields) or mark.get("captured_at")!=row.get("locked_at"):return None
    if (mark.get("model_points_source"),mark.get("market_points_source"),mark.get("points_source"))!=("standalone_direction_model","published_official_odds_devig_rounded","seven_dimension_combined"):return None
    raw=[row.get(k) for k in ("model_points","market_points","points")]
    if not all(isinstance(v,dict) and set(v)==set(LABELS) and all(type(p)is int and 0<=p<=100 for p in v.values()) and sum(v.values())==100 for v in raw):return None
    prices=quotes(row)
    if not prices:return None
    inv=[1/v for v in prices]; rounded=[round((v/sum(inv))*100) for v in inv]
    rounded[rounded.index(max(rounded))]+=100-sum(rounded)
    if raw[1]!=dict(zip(LABELS,rounded)):return None
    return tuple(probability(v) for v in raw)


def error_summary(rows):
    if not rows:return {"fixtures":0,"brier":None,"log_loss":None,"zero_actual_probability":0}
    brier = sum(sum((p-(i==actual))**2 for i,p in enumerate(probs)) for probs,actual in rows)/len(rows)
    zeros = sum(probs[actual]==0 for probs,actual in rows)
    loss = None if zeros else sum(-log(probs[actual]) for probs,actual in rows)/len(rows)
    return {"fixtures":len(rows),"brier":round(brier,6),"log_loss":None if loss is None else round(loss,6),"zero_actual_probability":zeros}


def describe(history, now=None, league_results=None):
    now = now or datetime.now(CST)
    outcomes=official_outcomes(history,now)
    # Do not join diagnostics recorded at a different moment or backfill the
    # old locks. Only the atomic archive marker certifies the three inputs.
    counts=Counter(); used=set(); groups={name:[] for name in BAND_NAMES}
    metrics=defaultdict(list); paired=defaultdict(list)
    for row in history.get("sale",[]):
        if not isinstance(row,dict):counts["invalid_lock_or_odds"]+=1;continue
        sig=signature(row)
        if not sig or sig[4]>now:counts["invalid_lock_or_odds"]+=1;continue
        ident,prices,*_=sig
        if ident[0] in used:counts["duplicate_official_id"]+=1;continue
        used.add(ident[0]); counts["valid_locked_fixtures"]+=1
        score=outcomes.get(ident)
        if score == "void":counts["void"]+=1;continue
        if score is None:counts["pending_official_result"]+=1;continue
        counts["settled_official_fixtures"]+=1
        actual=0 if score[0]>score[1] else 1 if score[0]==score[1] else 2
        inv=tuple(1/o for o in prices); market=tuple(p/sum(inv) for p in inv)
        combined=probability(row.get("points"))
        archive=archived_triplet(row)
        independent=archive[0] if archive else None
        metrics["market"].append((market,actual))
        if combined is not None:metrics["combined"].append((combined,actual))
        if independent is None:counts["missing_same_lock_independent_vector"]+=1
        else:
            metrics["independent"].append((independent,actual))
            counts["complete_same_lock_three_vectors"]+=1
            for label,p in zip(("independent","market","combined"),archive):
                paired[label].append((p,actual))
        for i,price in enumerate(prices):
            index=next(j for j in range(len(BAND_NAMES)) if BANDS[j]<=price<BANDS[j+1])
            groups[BAND_NAMES[index]].append((ident[0],market[i],int(i==actual)))
    bands={}
    for name,entries in groups.items():
        n=len(entries); count=len({x[0] for x in entries}); actual=sum(x[2] for x in entries)
        mean=sum(x[1] for x in entries)/n if n else None
        bands[name]={"fixtures":count,"outcome_quotes":n,"observed_outcomes":actual,
                     "market_mean_probability":round(mean,6) if n else None,
                     "observed_frequency":round(actual/n,6) if n else None,
                     "signed_calibration_error":round(actual/n-mean,6) if n else None}
    training_count=sum(len(block.get("rows",[])) for block in (league_results or {}).values() if isinstance(block,dict))
    return {"schema":"v150-descriptive-audit-v1","status":"descriptive_only" if counts["settled_official_fixtures"] else "no_settled_samples",
            "counts":{k:counts[k] for k in ("valid_locked_fixtures","settled_official_fixtures","pending_official_result","void","invalid_lock_or_odds","duplicate_official_id","missing_same_lock_independent_vector","complete_same_lock_three_vectors")},
            "by_quote_band":bands,"probability_errors":{k:error_summary(metrics[k]) for k in ("independent","market","combined")},
            "same_lock_paired_errors":{k:error_summary(paired[k]) for k in ("independent","market","combined")},
            "external_consensus_research":__import__("external_consensus_research").summarize(history,now),
            "market_dependency":dependency_notes(),
            "selection_bias":{"status":"not_assessed","training_rows":training_count,"reason":"No complete common-time official sale roster and full same-league fixture cohort. Historical training results do not prove sale status.",
                              "required_fields":["league_id","season","fixture_id","home_id","away_id","kickoff_utc","complete_roster_source","roster_as_of","roster_complete","verified_sale_status","official_result_source"],
                              "sale_status_categories":["confirmed_on_sale","confirmed_not_offered","unknown"]},
            "notes":["Pre-sale quote bands include all three outcomes, with unique fixture counts; the observations are not independent.","Market error over all fixtures uses exact de-vig probabilities from the original locked odds. The same-lock paired comparison uses all three explicitly archived integer-percent vectors, including the rounded market vector.","No post-result odds, inferred selections, backfilled independent forecasts, stake or profitability estimates.","This observational report does not change selection, scoring or model weights."]}


def main():
    data=Path(__file__).resolve().parent/"data"
    history=json.loads((data/"history.json").read_text(encoding="utf-8"))
    training=json.loads((data/"league_results.json").read_text(encoding="utf-8"))
    print(json.dumps(describe(history,league_results=training),ensure_ascii=False,indent=2))


if __name__=="__main__":main()
