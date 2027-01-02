"""On the days refused for dear premium: is there a part, known beforehand, that earned in both halves? Chosen on 2021-24 only, judged on 2025-26."""
from s2 import *
import datetime as dt
def dte(ix,d):
    x=dt.date.fromisoformat(str(d));w=(3 if x<dt.date(2025,9,1) else 1) if ix=='NIFTY' else (4 if x<dt.date(2025,1,3) else 1 if x<dt.date(2025,9,1) else 3);return (w-x.weekday())%7
RL={}
for ix in LOT:
    P=PP[ix];G=D[ix]['G'];d=G[:,1].astype(int);b=G[:,2];q=np.array([dte(ix,x) for x in D[ix]['day']]);n=q[d]-2*((q[d]+np.array([dt.date.fromisoformat(str(x)).weekday() for x in D[ix]['day']])[d])>4);T=n+(75-b)/75
    adr=P['adr'][d]/P['S'][d,0]*100;RL[id(G)]=(n,G[:,J['strad']]/np.sqrt(np.maximum(T,.05))/adr)
h=lambda G:RL[id(G)]
for ix in LOT:n,r=h(D[ix]['G']);print(ix,'sessions to expiry vs straddle%',{k:round(float(np.nanmedian(D[ix]['G'][n==k,J['strad']])),2) for k in range(5)},'rel quantiles',np.round(np.nanquantile(r,[.1,.3,.5,.7,.9]),2))
print('-- now, by sessions left to expiry')
for k in range(5):rp(f'all good setups, {k} sessions left',book2(lambda G:GOOD(G)&(h(G)[0]==k)))
print('-- dear days, option price against the usual daily range (low = option cheap for how much the market moves)')
qs=np.nanquantile(np.concatenate([h(D[ix]['G'])[1][DR(D[ix]['G'])] for ix in LOT]),[.2,.4,.6,.8])
for a,b in zip(np.r_[-9,qs],np.r_[qs,99]):rp(f'{a:.2f} to {b:.2f}',book2(lambda G:DR(G)&(h(G)[1]>a)&(h(G)[1]<=b)))
best=[]
fl={'mom6':(1,1.5),'volx':(1.2,1.6),'body':(.7,.85),'gap':(0,.15),'dayp':(.3,.6),'vwd':(1,2),'far':(.5,1),'trend5':(0,1),'tight':(-.9,-.75)}
base=lambda G:DR(G)
import io,contextlib
def tot(T,late):
    y=np.array([t[4] for t in T if (t[0]>='2025')==late]);return y.sum(),len(y),(y>0).mean()
R=[]
for n,v in fl.items():
    for t in v:
        for f in (None,0,1,2,3,4):
            for s in(0,1,-1):
                m=lambda G:DR(G)&((c(n,G)>t) if t>-.5 else (c(n,G)<-t))&((G[:,0]==f) if f is not None else True)&((G[:,3]==s) if s else True)
                T=book2(m)
                if len(T)<200:continue
                a=tot(T,False);b=tot(T,True);R.append((a[0],b[0],a[1],b[1],n,t,f,s))
R.sort(reverse=True);print('tried',len(R),'in gain before 2025',sum(r[0]>0 for r in R),'of those also after',sum(r[0]>0 and r[1]>0 for r in R),'sum after of the best ten',round(sum(r[1] for r in R[:10])))
for r in R[:10]:print([round(x) if isinstance(x,float) else x for x in r[:4]],r[4:])
