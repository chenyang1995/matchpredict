"""Render the already-approved factual market comparison as a public data artifact.
This does not run the seven-dimensional forecast, change model records or settle a ledger.
Inputs are private verified records; only approved descriptive fields are exported.
"""
import argparse
import json
from pathlib import Path

LABELS = ("主胜", "平", "客胜")
def generate(official, comparison):
    if not official.get("source_verified") or official.get("eligible_for_forecast"):
        raise ValueError("expected verified descriptive snapshot, not forecast")
    rows = []
    by_no = {r["no"]: r for r in comparison["rows"]}
    for r in official["rows"]:
        q = by_no[r["number"]]
        if (r["home"],r["away"]) != (q["home"],q["away"]):
            raise ValueError("fixture mismatch")
        if r["issue_date"] != "2026-12-26" or q["strict_comparability"]:
            raise ValueError("unexpected scope")
        ext = q["api_median_normalized_probabilities"]
        own = q["screenshot_normalized_probabilities"]
        if len(ext)!=3 or len(own)!=3 or any(not 0<=v<=100 for v in ext+own):
            raise ValueError("invalid probabilities")
        order = sorted(range(3),key=lambda i:ext[i], reverse=True)
        rank = {"direction": LABELS[order[0]], "dual":[LABELS[i] for i in order[:2]], "probability":ext[order[0]]} if (
            q["books"]>=8 and q["max_absolute_difference_pp"]<=8 and ext[order[0]]>=48 and ext[order[0]]-ext[order[1]]>=12
        ) else None
        sp=[r["odds"][k] for k in ("home","draw","away")]
        hsp=[r["handicap_odds"][k] for k in ("home","draw","away")]
        if any(v<=1 for v in sp+hsp):raise ValueError("invalid odds")
        official_water=q["screenshot_overround_percent"];external_water=q["api_median_overround_percent"]
        price_comparison={"official_overround_percent":official_water,"external_median_overround_percent":external_water,
                          "overround_gap_pp":round(official_water-external_water,2),"official_return_index_percent":round(100/(1+official_water/100),2),
                          "external_return_index_from_median_percent":round(100/(1+external_water/100),2)}
        rows.append({"match_no":r["number"],"kickoff":r["kickoff_beijing"],"home":r["home"],"away":r["away"],"league":"英超","issue_date":r["issue_date"],
                     "reference":{"sp":sp,"handicap":r["handicap"],"handicap_sp":hsp,"snapshot_overround":q["screenshot_overround_percent"],
                                  "external_overround":q["api_median_overround_percent"],"max_gap_pp":q["max_absolute_difference_pp"],"source_count":q["books"],
                                  "screenshot_probs":own,"external_probs":ext,"rank":rank,"price_comparison":price_comparison}})
    if len(rows)!=6 or len({r["match_no"] for r in rows})!=6:
        raise ValueError("unexpected fixture count")
    return {"schema":"market-reference-v1","issue_date":"2026-12-26","prepared_at":official["official_page_observed_at"],
            "api_coverage_checked_at":comparison["checked_at"],"official_quote_at":official["source_quote_at"],"api_quote_at":comparison["rows"][0]["api_snapshot_update"],"rows":rows}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("official",type=Path);p.add_argument("comparison",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    a.output.write_text(json.dumps(generate(json.loads(a.official.read_text()),json.loads(a.comparison.read_text())),ensure_ascii=False,indent=2)+"\n")
