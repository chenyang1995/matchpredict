"""Apply explicitly cross-checked missing fixture results without inventing predictions."""
import re


def apply(history, repairs, timestamp):
    corrected = 0
    for repair in repairs:
        if not re.fullmatch(r"\d+:\d+", repair.get("score", "")):
            continue
        match = [r for r in history.get("draws", [])
                 if all(r.get(k) == repair.get(k) for k in ("kickoff", "match_no", "home", "away"))]
        if len(match) != 1:
            continue
        row = match[0]
        if row.get("result") or row.get("score") or row.get("void"):
            continue
        if len(set(repair.get("sources", []))) < 2:
            continue
        h, a = map(int, repair["score"].split(":"))
        row.update(score=repair["score"], half=repair.get("half"),
                   result="主胜" if h > a else "客胜" if h < a else "平",
                   settled_at=timestamp, result_source="第三方开奖公告交叉核对",
                   result_sources=repair["sources"], official_confirmation=False)
        corrected += 1
    return corrected
