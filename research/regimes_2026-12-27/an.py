import numpy as np,json
z=np.load('ph.npz');SG,P,RR,U,sz,tr,hv,ds,S,PH=(z[k] for k in('SG','P','RR','U','sz','tr','hv','d','S','PH'));nl=int(z['nl']);T=len(ds)
Q=np.full_like(P,-1);Q[:,1:]=P[:,:-1]                         # the phase before the signal day
mon=np.array([int(d[:4])*12+int(d[4:6]) for d in ds]);cut=int(np.searchsorted(ds,'20220101'))
B=np.full((2,4,T),np.nan)
for s in(0,1):
    for e in range(4):
        X=np.where(U if s==0 else U&sz,RR[s,e],np.nan)
        with np.errstate(all='ignore'):B[s,e]=np.nanmean(X,0)
def st(r,b,m):
    if len(r)<8:return None
    u,k=np.unique(m,return_inverse=True);d=r-b
    def t(x):y=np.bincount(k,x-x.mean());return float(x.mean()/max(np.sqrt((y**2).sum())/len(x),1e-9))
    return dict(n=len(r),avg=round(float(r.mean()),3),win=round(100*float((r>0).mean())),pf=round(float(r[r>0].sum()/max(-r[r<0].sum(),1e-9)),2),t=round(t(r),1),edge=round(float(d.mean()),3),te=round(t(d),1),mo=len(u))
def get(mask,s,e):
    i,t=np.where(mask);r=RR[s,e][i,t];k=np.isfinite(r);r,t=r[k],t[k];b=B[s,e][t];a=t<cut-(40 if e in(0,1) else 5 if e==2 else 20)
    return st(r[a],b[a],mon[t[a]]),st(r[t>=cut],b[t>=cut],mon[t[t>=cut]])
EX=['1:2','trail','5d','20d'];TR=['up','side','down'];f=lambda x:f"{x['n']:6d} win{x['win']:3d} pf{x['pf']:5.2f} avg{x['avg']:+.3f} edge{x['edge']:+.3f} te{x['te']:+.1f}" if x else '-'
print('== any share, by phase / market (trail exit; buy)')
for k in range(8):print(PH[k],'|',*(f(x) for x in get(U&(Q==k),0,1)),'| short',*(f(x) for x in get(U&sz&(Q==k),1,3)))
for a in range(3):
    for v in(0,1):m=(tr==a)&(hv==v);print(TR[a],'vix hi' if v else 'vix lo',m.sum(),'|',*(f(x) for x in get(U&m,0,1)),'| short',*(f(x) for x in get(U&sz&m,1,3)))
out=[]
for i,k in enumerate(S):
    s=int(i>=nl)
    for e in range(4):
        for p in(-1,*range(8)):
            M=SG[i] if p<0 else SG[i]&(Q==p)
            for a in(-1,0,1,2):
                for v in(-1,0,1):
                    m=((tr==a) if a>=0 else np.ones(T,bool))&((hv==v) if v>=0 else True)
                    x,y=get(M&m,s,e);out.append(dict(k=str(k),s=s,e=e,p=p,a=a,v=v,x=x,y=y))
json.dump(out,open('an.json','w'))
