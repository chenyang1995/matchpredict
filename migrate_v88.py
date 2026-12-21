"""One-time migration. Keep old snapshots, exclude unallocatable tickets, seal the old direction archive."""
import math
import re
import pipeline as mp
import direction_feed
import match_analysis


def reconcile(ledger):
    if ledger.get("v88_review") is not None:
        return
    review = {"totals":{k:ledger.get(k) for k in ("balance","invested","payout")},"orders":[]}
    keep = []
    for order in ledger["orders"]:
        unit = 2*math.prod(len(l["pick"]) for l in order["legs"])
        missing = any((leg.get("odds",{}).get(mp.LABEL_ODDS[name]) or 0)<=1
                      for leg in order["legs"] for name in leg["pick"])
        if not unit or order["stake"]%unit or missing:
            review["orders"].append(order)
        else:
            keep.append(order)
    ledger.update(orders=keep,v88_review=review,invested=sum(r["stake"] for r in keep),
                  payout=round(sum(r.get("payout",0) for r in keep),2))
    ledger["balance"]=round(ledger["initial"]+ledger["payout"]-ledger["invested"],2)


def main():
    board=mp.load("board.json",None)
    ledger=mp.load("ledger.json",None)
    history=mp.load("history.json",None)
    if not all((board,ledger,history)):
        raise ValueError("missing data")
    if ledger.get("desk"):
        return
    reconcile(ledger)
    for name in ("board","primary","secondary","singles"):
        for row in board.get(name,[]):
            if row.get("analysis") or not row.get("model_points") or mp.match_started(row):
                continue
            found=re.search(r"本场期望进球([\d.]+)对([\d.]+)",row.get("context") or "")
            if found:
                lh,la=map(float,found.groups())
                g=match_analysis.score_markets(lh,la,mp.RHO,row.get("handicap"),mp.tau)
                row["analysis"]=dict(match_analysis.diagnostic(g,row,None,[]),approx=True)
    for row in history.get("search",[]):
        m=re.search(r"综合分\s*(\d+)，上榜",row.get("reason") or "")
        if row.get("listed") and m:
            row["confidence"]=int(m.group(1))
    board.update(mp.history_public(history,ledger))
    direction_feed.emit(history,ledger,board)
    ledger["desk"]["updated_at"]=board.get("updated_at")
    assert "direction" not in board and "direction" not in history
    print("Archived invalid historical simulations",len(ledger["v88_review"]["orders"]))
    print("Migrated",len(ledger["desk"]["watch"]),"independent fixtures")
    for name,data in [("ledger",ledger),("board",board),("history",history),("match-search",history["search"])]:
        mp.save(name+".json",data)


if __name__=="__main__":
    main()
