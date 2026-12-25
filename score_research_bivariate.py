"""Existing private V147 bivariate Poisson implementation, offline only.
The independent common-component model is X=U+W, Y=V+W.
No third-party project code copied, only standard SciPy numerical primitives.
Reference: Karlis & Ntzoufras (2003), doi:10.1111/1467-9884.00366.
"""
import math
import numpy as np
from scipy.optimize import minimize
from scipy.special import gammaln,logsumexp
from scipy.stats import poisson
DAYS=86400.
MAX=23
N=np.arange(MAX+1)
def bp_fit(rows,when,halflife=180):
 teams=sorted({x for row in rows for x in row[:2]});M=len(teams);idx={t:i for i,t in enumerate(teams)}
 h=np.array([idx[r[0]] for r in rows]);a=np.array([idx[r[1]] for r in rows])
 gh=np.array([r[2] for r in rows]);ga=np.array([r[3] for r in rows])
 weights=np.array([math.exp(-math.log(2)*(when-r[4]).total_seconds()/DAYS/halflife) for r in rows])
 K=np.arange(min(gh.max(),ga.max())+1)[None,:]
 H=gh[:,None]-K;A=ga[:,None]-K;valid=(H>=0)&(A>=0)
 H=np.maximum(H,0);A=np.maximum(A,0)
 C=-gammaln(H+1)-gammaln(A+1)-gammaln(K+1);C=np.where(valid,C,-np.inf)
 ridge=1.5
 def fn(x):
  att=x[:M];defe=x[M:2*M];inter,home,logc=x[-3:]
  eh=inter+home+att[h]-defe[a];ea=inter+att[a]-defe[h];mu=np.exp(eh);nu=np.exp(ea);c=math.exp(logc)
  T=C+H*eh[:,None]+A*ea[:,None]+K*logc
  lse=logsumexp(T,axis=1)
  ek=(np.exp(T-lse[:,None])*K).sum(axis=1)
  loss=-np.sum(weights*(lse-mu-nu-c))+ridge/2*(att@att+defe@defe)
  g1=weights*(gh-ek-mu);g2=weights*(ga-ek-nu)
  gatt=np.bincount(h,weights=g1,minlength=M)+np.bincount(a,weights=g2,minlength=M)-ridge*att
  gdef=-np.bincount(a,weights=g1,minlength=M)-np.bincount(h,weights=g2,minlength=M)-ridge*defe
  grad=np.r_[gatt,gdef,np.sum(g1+g2),np.sum(g1),np.sum(weights*(ek-c))]
  return loss,-grad
 x=np.r_[np.zeros(2*M),math.log(1.25),.2,math.log(.07)]
 res=minimize(fn,x,method='L-BFGS-B',jac=True,bounds=[(-1.5,1.5)]*(2*M)+[(-1.8,1.2),(-.2,.8),(-9.,math.log(.6))],options={'maxiter':180,'ftol':1e-10})
 if not np.isfinite(res.fun): raise ValueError('biv fit failed')
 x=res.x
 def predict(hi,ai):
  h,a=idx[hi],idx[ai]
  xh=math.exp(x[-3]+x[-2]+x[h]-x[M+a]);xa=math.exp(x[-3]+x[a]-x[M+h]);c=math.exp(x[-1]);return xh,xa,c
 return predict,float(math.exp(x[-1])),bool(res.success)
def bp_dist(h,a,c):
 # X=Poi(h)+Z, Y=Poi(a)+Z; Z=Poi(c)
 base=np.outer(poisson.pmf(N,h),poisson.pmf(N,a))
 q=base*poisson.pmf(0,c)
 for k in range(1,MAX+1):q[k:,k:]+=poisson.pmf(k,c)*base[:-k,:-k]
 return q/q.sum()
