"""Independent score/total experimental core (stdlib, no network or production writes).
Not activated or imported by the MatchPredict production pipeline.
Calibrations frozen from the Aug–Sep 2026 historical validation set; historical
out-of-sample reports used separately trained calibration sets for each window.
Only complete, clearly pre-match inputs may be evaluated by a caller.
"""
from math import exp,log,isfinite
from datetime import datetime,timedelta,timezone
from dataclasses import dataclass

HALF_LIFE=180.0
RIDGE=40.0
CALIBRATION_CUTOFF='2026-10-01T00:00:00+00:00'
# Fitted on the 992 earlier records only (not on Oct–Dec held-out labels).
TOTAL_OFFSET=(-0.032420794995794484, -0.07799319460570275, -0.14929945105157055, -0.0012884057809222317, 0.08217245757842602, 0.0103056199594782, -0.001584954691381712, 0.17010872358746773)
CONDITIONAL=(-0.06494997503874933, 0.17312353190610247)
MODEL_ID='pacecal-dc-conditional-shadow-v1'

def clamp(x,lo,hi):return min(hi,max(lo,x))
def normal(values):
 vals=list(values);total=sum(vals)
 if not vals or not all(isfinite(x) and x>=0 for x in vals) or total<=0:raise ValueError('invalid probabilities')
 return [v/total for v in vals]

def aware(t):
 if t.tzinfo is None:raise ValueError('timezone required')
 return t.astimezone(timezone.utc)

@dataclass(frozen=True)
class PaceFit:
 intercept:float
 effects:dict
 sample:int
 as_of:str

def fit_pace(rows, as_of, min_samples=100):
 """Rows: home ID, away ID, full-time score, kickoff datetime.
 Strict safety buffer: no target/too-recent results; no target outcome.
 Coordinate Newton maximizes same regularized Poisson objective as scipy lab.
 """
 now=aware(as_of);cutoff=now-timedelta(hours=3);samples=[];seen=set()
 for h,a,gh,ga,kickoff in rows:
  t=aware(kickoff)
  if t>=cutoff or h==a or gh is None or ga is None or gh<0 or ga<0:continue
  key=(h,a,t)
  if key in seen:raise ValueError('duplicate fixture input')
  seen.add(key)
  samples.append((h,a,gh+ga,exp(-log(2)*(now-t).total_seconds()/86400/HALF_LIFE)))
 if len(samples)<min_samples:return None
 teams=sorted({t for h,a,_,_ in samples for t in (h,a)},key=str)
 effects={team:0. for team in teams};ix={team:[] for team in teams}
 for i,(h,a,_,_) in enumerate(samples):ix[h].append(i);ix[a].append(i)
 beta=clamp(log(max(.01,sum(r[2] for r in samples)/len(samples))),-.5,2.)
 mu=[exp(beta)]*len(samples)
 for step in range(250):
  biggest=0.
  for team in [None,*teams]:
   indices=range(len(samples)) if team is None else ix[team]
   old=beta if team is None else effects[team]
   lam=0. if team is None else RIDGE
   grad=sum(samples[i][3]*(mu[i]-samples[i][2]) for i in indices)+lam*old
   curv=sum(samples[i][3]*mu[i] for i in indices)+lam
   val=clamp(old-clamp(grad/curv,-.5,.5),-.5 if team is None else -.8,2. if team is None else .8)
   diff=val-old
   if diff:
    scale=exp(diff)
    for i in indices:mu[i]*=scale
   if team is None:beta=val
   else:effects[team]=val
   biggest=max(biggest,abs(diff))
  if biggest<1e-9:break
 return PaceFit(beta,effects,len(samples),now.isoformat())

def expected_total(fit,h,a):
 if fit is None:raise ValueError('pace fit unavailable')
 return exp(fit.intercept+fit.effects.get(h,0.)+fit.effects.get(a,0.))

def calibrated_totals(mu,offset=TOTAL_OFFSET):
 if not isfinite(mu) or mu<=0 or len(offset)!=8:raise ValueError('invalid mean/offset')
 p=[exp(-mu)]
 for n in range(1,7):p.append(p[-1]*mu/n)
 p.append(max(0.,1-sum(p)))
 return normal([x*exp(off) for x,off in zip(p,offset)])

def conditional_scores(base,totals,params=CONDITIONAL):
 """base(h,a) must be unconditioned DC distribution, NOT forced to seven-dim direction.
 The total 7+ bucket contains every >=7 grid cell. Returns complete joint grid.
 """
 if len(base)<8 or any(len(r)!=len(base) for r in base) or len(totals)!=8:raise ValueError('invalid grid/bucket count')
 vals=normal(v for row in base for v in row);n=len(base);target=normal(totals)
 temp,draw=params;weights=[(max(v,1e-15)**(1+temp))*exp(draw if h==a else 0.) for h in range(n) for a in range(n) for v in [vals[h*n+a]]]
 bucket=[0.]*8
 for h in range(n):
  for a in range(n):bucket[min(h+a,7)]+=weights[h*n+a]
 if any(x<=0 for x in bucket):raise ValueError('empty score bucket')
 return [[weights[h*n+a]*target[min(h+a,7)]/bucket[min(h+a,7)] for a in range(n)] for h in range(n)]

def snapshot(base,fit,home,away,lock_at,kickoff):
 """Create pure observational output; caller must keep separate write-once book."""
 lock,match=aware(lock_at),aware(kickoff)
 if lock>=match or lock<aware(datetime.fromisoformat(CALIBRATION_CUTOFF)):raise ValueError('not a valid pre-match lock')
 if fit is None or aware(datetime.fromisoformat(fit.as_of))>lock:raise ValueError('fit not available at lock')
 if home not in fit.effects or away not in fit.effects:raise ValueError('unknown teams: no shadow forecast')
 totals=calibrated_totals(expected_total(fit,home,away))
 joint=conditional_scores(base,totals)
 top=sorted(((h,a,p) for h,row in enumerate(joint) for a,p in enumerate(row)),key=lambda v:-v[2])[:3]
 span=max(range(7),key=lambda x:totals[x]+totals[x+1])
 return dict(model=MODEL_ID,locked_at=lock.isoformat(),kickoff=match.isoformat(),data_as_of=fit.as_of,sample=fit.sample,totals=totals,score_matrix=joint,score_top3=top,total_span=[span,span+1])
