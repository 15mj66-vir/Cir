from wf import *
import numba as nb
P=np.load(W+'P.npy')
cl=np.where(np.isnan(C),np.nan,C);CF=cl.copy()
for t in range(1,T):CF[:,t]=np.where(np.isnan(CF[:,t]),CF[:,t-1],CF[:,t])
def port(sel,score,e,mx=2,mn=0,risk=2000.,pct=None,cap=2e6,maxw=.10,start=2018,end=2026,lim=60,nosec=True,detail=False):
    """Each evening the best new names are chosen; bought at the next open. Cash account, no borrowing."""
    Rv=R[:,e];s=CB[e][0];m=sel&(D>0)&~np.isnan(Rv)&(yr[J]>=start)&(yr[J]<=end);ids=np.where(m)[0];ids=ids[np.lexsort((-score[ids],J[ids]))]
    by={}
    for i in ids:by.setdefault(J[i],[]).append(i)
    cash=cap;op={};eq=[];tr=[];t0=np.where(yr==start)[0][0];t1=np.where(yr==end)[0][-1];days=0
    for t in range(t0,t1+1):
        for nm in [k for k,v in op.items() if v[1]<=t]:
            v=op.pop(nm);cash+=v[2]*v[0]+v[4]
        val=sum(v[0]*CF[k,t] for k,v in op.items());E_=cash+val;eq.append(E_);n_=0
        for i in by.get(t,[]):
            if n_>=mx or len(op)>=lim:break
            nm=I[i]
            if nm in op or XD[i,e]<=t:continue
            en=O[nm,t+1] if t+1<T else np.nan
            if np.isnan(en):continue
            per=s*float(X[K['atr']][nm,t]);r=risk if pct is None else pct*E_;q=int(min(r/per,maxw*E_/en,cash/en))
            if q<1 or q*per<.5*r:continue
            pnl=Rv[i]*per*q;cash-=q*en;op[nm]=(q,XD[i,e],en,per,pnl);n_+=1;tr.append((t,i,pnl,Rv[i],XD[i,e]))
    eq=np.array(eq);eq[-1]=cash+sum(v[0]*CF[k,t1] for k,v in op.items());dd=1-eq/np.maximum.accumulate(eq);y=yr[t0:t1+1];a=np.array([x[2] for x in tr]);Y={}
    p0=cap
    for z in range(start,end+1):q=eq[y==z][-1];Y[z]=round(100*(q/p0-1),1);p0=q
    yrs=(t1-t0+1)/248;o=dict(n=len(a),perday=round(len(a)/(t1-t0+1),2),win=round(100*(a>0).mean()),pf=round(a[a>0].sum()/-a[a<0].sum(),2),net=round(eq[-1]-cap),cagr=round(100*((eq[-1]/cap)**(1/yrs)-1),1),dd=round(100*dd.max(),1),Y=Y)
    return (o,tr,eq) if detail else o
if __name__=='__main__':
    kq=lambda *a:np.isin(Q,[KY.index(k) for k in a]);st=STG[J];mom=np.asarray(X[K['ret120']])[I,J];at=np.asarray(X[K['atr']])[I,J]/C[I,J];calm=mom/at
    core=kq('MOM6','B250','B20','B55','VCP','NR7','RETEST','CB');rnd=np.random.default_rng(5).random(len(I))
    for nm,sel,sc in [('random long',Q==KY.index('RAND'),rnd),('core, momentum',core,mom),('core, mom/vol',core,calm),('core, no Distribution',core&(st!=1),calm),('core, Markup+Accum',core&((st==0)|(st==3)),calm),('ML',(Q!=KY.index('RAND')),P),('ML no Distr',(Q!=KY.index('RAND'))&(st!=1),P)]:
        for e in [(3.,0,0,90),(3.,4.,0,90),(4.,6.,0,90),(3.,0,0,20),(2.,0,2.,5),(2.,0,0,1)]:
            print(f'{nm:22s}{str(e):18s}',port(sel,sc,CB.index(e)),flush=True)
