"""Official published schedule is read-only and never a quote or a recommendation."""
from datetime import timedelta
import re
from sale_fresh import strict_time
from research_epoch import META, START
WEEK="一二三四五六日"
HORIZON_DAYS=5

def issue_day(match_no,kickoff):
    if not isinstance(match_no,str) or not re.fullmatch(r"周[一二三四五六日]\d{3}",match_no):return None
    kick=strict_time(kickoff)
    if not kick:return None
    d=kick.date();named=WEEK.index(match_no[1]);delta=(d.weekday()-named)%7
    # Cross-midnight Saturday numbered game belongs to Saturday, not Sunday.
    return d-timedelta(days=delta) if delta in (0,1) else None

def schedule_rows(doc,observed_at,now,source):
    at=strict_time(observed_at)
    if not isinstance(doc,dict) or doc.get("success") is not True or not at or not START<=at<=now:return []
    value=doc.get("value")
    groups=value.get("matchInfoList") if isinstance(value,dict) else None
    if not isinstance(groups,list):return []
    rows=[]
    for group in groups:
        if not isinstance(group,dict) or not isinstance(group.get("subMatchList"),list):continue
        for r in group["subMatchList"]:
            if not isinstance(r,dict) or r.get("isHide") not in (False,0,"0",None):continue
            no,uid=r.get("matchNumStr"),r.get("matchId")
            if not isinstance(r.get("matchDate"),str) or not isinstance(r.get("matchTime"),str):continue
            ko=r["matchDate"]+" "+r["matchTime"][:5]
            kick=strict_time(ko);day=issue_day(no,ko)
            if not uid or not kick or not day or kick<=now or not now.date()<=day<=now.date()+timedelta(days=HORIZON_DAYS):continue
            if not all(isinstance(r.get(k),str) and r[k].strip() for k in ("homeTeamAbbName","awayTeamAbbName")):continue
            # Only recognized live/pre-sale rows from HAD itself. Unknown, hidden,
            # abandoned and settled statuses are deliberately not projected.
            status=r.get("matchStatus")
            if status not in ("Selling","NotSelling","Scheduled","Waiting"):continue
            rows.append({**META,"official_match_id":str(uid),"match_no":no,"issue_date":day.isoformat(),"kickoff":ko,
                         "home":r["homeTeamAbbName"],"away":r["awayTeamAbbName"],"league":r.get("leagueAbbName") or "",
                         "schedule_status":"published","source":source,"schedule_observed_at":observed_at})
    from collections import Counter
    count=Counter(r["official_match_id"] for r in rows);counter=Counter((r["issue_date"],r["match_no"]) for r in rows)
    return sorted((r for r in rows if count[r["official_match_id"]]==1 and counter[(r["issue_date"],r["match_no"])]==1),key=lambda r:(r["issue_date"],r["kickoff"],r["match_no"]))
