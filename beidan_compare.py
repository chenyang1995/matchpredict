"""Read-only comparison of two independent paper accounts from the common start day.
No writes to either ledger. Only summary output (not prediction or result records).
"""
from __future__ import annotations
from pathlib import Path
from decimal import Decimal
import json
import mixed_replay as jc
from beidan import DATA, ROOT, BASE, read, write
from official_results import EPOCH,EPOCH_START,active_epoch,when

PAIRS=[
    ("方向单向","had1","方向单向"),
    ("方向双向","had2","方向双向"),
    ("让球单向","hhad1","方向单向"),
    ("让球双向","hhad2","方向双向"),
    ("进球数单选","ttg1","进球数首选"),
    ("进球数双选","ttg2","进球数双选"),
    ("比分首选","crs1","比分首选"),
    ("比分前三","crs3","比分前三"),
]
def metric(entries):
    count=len(entries);gross=round(sum(x[0] for x in entries),2);cost=float(BASE)*count
    return dict(count=count,hits=sum(x[1] for x in entries),cost=cost,return_=gross,net=round(gross-cost,2),
                roi=round(100*(gross-cost)/cost,2) if cost else None)

def report(jch,bh,bl,updated):
    if not all(active_epoch(x) for x in (jch,bh,bl)):return dict(type="comparison-only",research_epoch=EPOCH,epoch_started_at=EPOCH_START,state="unavailable",rows=[])
    start=bh.get("start") or bl.get("start")
    verified={k:[r for r in jch.get(k,[]) if r.get("official_confirmation") is True] for k in ("draws","sale","comparison","primary","secondary","listed","search")}
    outcomes=jc.result_index(verified)
    half={jc.key(r):r.get("half") for r in verified.get("draws",[]) if r.get("kickoff") and r.get("match_no")}
    rows={};seen=set()
    if start:
        for r in jch.get("mixed_replay",[]):
            at=when(r.get("at"));kick=when(r.get("kickoff"),True)
            if r.get("scope")!="open" or r.get("day","")<start or not at or not kick or not when(EPOCH_START)<=at<kick:continue
            try:k=jc.key(r);score=outcomes.get(k)
            except KeyError:continue
            if k in seen or score in (None,"void"):continue
            seen.add(k)
            for name,factor,_ in jc.variants(r,score,half.get(k),"single"):
                if name in {p[1] for p in PAIRS}:rows.setdefault(name,[]).append((float(BASE)*factor,int(factor>0)))
    north={}
    for order in bl.get("records",[]):
        at=when(order.get("created_at"))
        if not at or at<when(EPOCH_START) or order.get("research_epoch")!=EPOCH or not start or order.get("date","")<start or len(order.get("legs",[]))!=1:continue
        s=order.get("settlement")
        if not s or s.get("status")!="settled" or s.get("cost")!=float(BASE):continue
        k=(order["strategy"],order.get("kind"))
        north.setdefault(k,[]).append((s["return"],int(s["hit"])))
    result=[]
    for title,j,n in PAIRS:
        a=metric(rows.get(j,[]));b=metric(north.get((n,"dc20_market80"),[]));baseline=metric(north.get((n,"market_baseline"),[]))
        result.append(dict(name=title,jc=a,beidan=b,beidan_baseline=baseline,
                           enough=a["count"]>=100 and b["count"]>=100))
    return dict(type="comparison-only",research_epoch=EPOCH,epoch_started_at=EPOCH_START,start=start,updated_at=updated,unit=100,rows=result)

def main():
    j=read(ROOT/"data"/"history.json",{})
    bh=read(DATA/"history.json",{});bl=read(DATA/"ledger.json",{})
    b=read(DATA/"board.json",{})
    write(ROOT/"data"/"beidan_comparison.json",report(j,bh,bl,b.get("updated_at")))
if __name__=="__main__":main()
