import numpy as np
z=np.load('pan.npz');A=z['A'].astype(float);I=z['I'];ds=z['d'];O,H,L,C,V,TV=A;N,T=C.shape;U=np.load('ph.npz')['U'];cut=int(np.searchsorted(ds,'20220101'))
def rep(nm,r,per):
    """r: one net return per period, index = day it began."""
    out=[]
    for a,b in((260,cut),(cut,T)):
        x=np.array([v for t,v in r if a<=t<b and np.isfinite(v)]);out.append(f"n{len(x):4d} avg{100*x.mean():+.3f}% yr{100*((1+x).prod()**(per/len(x))-1):+6.1f}% t{x.mean()/x.std()*len(x)**.5:+.1f} win{100*(x>0).mean():.0f}%")
    print(f'{nm:52s}',' | '.join(out))
C5=np.full_like(C,np.nan);C5[:,5:]=C[:,5:]/C[:,:-5]-1
for cost in(0,.0035):
    for nm,sg in(('week losers, hold 5 days (Renaissance-type reversal)',1),('week winners, hold 5 days',-1)):
        r=[]
        for t in range(260,T-6,5):
            u=np.where(U[:,t]&np.isfinite(C5[:,t])&np.isfinite(O[:,t+1]))[0]
            if len(u)<60:continue
            p=u[np.argsort(sg*C5[u,t])[:20]];x=C[p,t+6-1+0]/O[p,t+1]-1;m=np.nanmean(C[u,t+5]/O[u,t+1]-1);r.append((t,np.nanmean(x)-cost))
        rep(f'{nm} cost {cost}',r,50)
r=[]
for t in range(260,T-6,5):
    u=np.where(U[:,t])[0];r.append((t,np.nanmean(C[u,t+5]/O[u,t+1]-1)))
rep('all liquid names, same weeks, no cost',r,50)
o,h,l,c=I[:4];ok=np.isfinite(c)
on=[(t,o[t+1]/c[t]-1) for t in range(T-1)];dy=[(t,c[t]/o[t]-1) for t in range(T)]
rep('NIFTY close to next open (night)',on,248);rep('NIFTY open to close (day)',dy,248)
import datetime as dt
wd=np.array([dt.date(int(d[:4]),int(d[4:6]),int(d[6:])).weekday() for d in ds])
for k,nm in enumerate(['Mon','Tue','Wed','Thu','Fri']):rep('NIFTY '+nm+' close-close',[(t,c[t]/c[t-1]-1) for t in range(1,T) if wd[t]==k],50)
f=[t for t in range(6,T) if wd[t]==4 or (wd[t]==3 and t+1<T and wd[t+1]<3)]
rep('NIFTY up Friday -> buy Fri close, sell Mon close',[(t,c[t+1]/c[t]-1-.0006) for t in f if t+1<T and c[t]>c[t-1]],25)
rep('NIFTY down Friday -> short to Mon close',[(t,-(c[t+1]/c[t]-1)-.0006) for t in f if t+1<T and c[t]<c[t-1]],25)
mon=np.array([d[:6] for d in ds]);r=[]
for t in range(1,T-5):
    if mon[t+2]!=mon[t+1] and mon[t+1]==mon[t]: r.append((t,c[t+5]/c[t]-1-.0006))
rep('turn of month: 2nd last day close, 5 days',r,12)
rep('NIFTY 3-day down -> next 3 days',[(t,c[t+3]/c[t]-1-.0006) for t in range(4,T-3) if c[t]<c[t-1]<c[t-2]<c[t-3]],30)
rep('NIFTY any 3 days',[(t,c[t+3]/c[t]-1) for t in range(4,T-3)],83)
