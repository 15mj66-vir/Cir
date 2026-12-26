import sys,pickle,json,datetime as dt,numpy as np
R='/home/claude/15mj66-vir/cir';sys.path[:0]=[R]
import quant as Q,rank,tactics as K,data as DD
z=np.load('panel.npz')
class H:pass
H=H();H.names=list(map(str,z['n']));H.days=list(map(str,z['d']));H.X=z['x'];C,T,U,B,RS=rank.cross(H);kk=U.any(1);N=[s for s,k in zip(H.names,kk) if k];C,U,RS=C[kk],U[kk],RS[kk]
SEC=json.load(open(R+'/sector.json'));M=K.market(C,U,RS,[SEC.get(s) for s in N]);n=len(H.days)
def ser(y):
    ds,o,h,l,c,v,*_=DD.daily(y,'12y');m={d.isoformat():(a,b,e,f) for d,a,b,e,f in zip(ds,o,h,l,c)};x=np.full((4,n),np.nan)
    for i,d in enumerate(H.days):
        if d in m:x[:,i]=m[d]
        elif i:x[:,i]=x[:,i-1]
    return x
nf=ser('^NSEI');vx=ser('^INDIAVIX');c=nf[3];b=max(np.where(~np.isfinite(c))[0],default=-1)+1;print('nifty from',H.days[b],'vix ok',np.isfinite(vx[3]).mean());c=np.nan_to_num(c,nan=np.nanmin(c));e20,e50,e200=(Q.ema(c,k) for k in(20,50,200))
hi=np.zeros(n);lo=np.zeros(n)
r=np.zeros(n)
for t in range(250,n):
    u=np.where(U[:,t])[0];w=C[u,t-249:t+1];hi[t]=(C[u,t]>=np.nanmax(w,1)).mean();lo[t]=(C[u,t]<=np.nanmin(w,1)).mean()
pickle.dump(dict(days=H.days,N=N,e=(c,e20,e50,e200),B=np.nan_to_num(B,nan=.5),osc=M['osc'],vix=vx[3],SR=M['SR'],RS=RS,hi=hi,lo=lo,sec=[SEC.get(s) for s in N]),open('mkt.pkl','wb'))
