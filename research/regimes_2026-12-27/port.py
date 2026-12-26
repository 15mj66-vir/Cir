import numpy as np
exec(open("ph.py").read().split("LONG=[")[0].replace("cache=True",""))
z=np.load('ph.npz');SG,P,U,S=(z[k] for k in('SG','P','U','S'));S=list(S);tr,hv=z['tr'],z['hv'];Q=np.full_like(P,-1);Q[:,1:]=P[:,:-1]
n=I[3].copy()
for t in range(1,T):
    if np.isnan(n[t]):n[t]=n[t-1]
n=np.nan_to_num(n,nan=n[~np.isnan(n)][0]);a,b,c2=sm(n,10),sm(n,20),sm(n,200)
with np.errstate(invalid='ignore'):q1=(a>b)&(a>sh(a))&(b>sh(b));up200=n>c2
O,H,L,C=A[:4];X12=np.full((N,T),np.nan);AT=np.full((N,T),np.nan)
for i in range(N):
    q=np.where(~np.isnan(C[i]))[0]
    if len(q)<260:continue
    c=C[i,q];pc=np.r_[c[0],c[:-1]];AT[i,q]=wil(np.maximum(H[i,q]-L[i,q],np.maximum(abs(H[i,q]-pc),abs(L[i,q]-pc))),14);X12[i,q]=sh(c,21)/sh(c,250)-1
def run(M,mx=10,new=2,risk=.005,t0=260,seed=None,cap=.10):
    """1-2 new names a day, strongest first; risk 0.5% of the account each, at most 10% of it in one name... trailing 3 ATR stop, checked on daily bars."""
    g=np.random.default_rng(seed);cash=1.;pos={};eq=np.ones(T);R=[];last={}
    for t in range(t0,T):
        for i in list(pos):
            p=pos[i]
            if np.isnan(C[i,t]):
                p['g']+=1
                if p['g']>15:cash+=p['q']*last[i]*.5;R.append((t,-1.));del pos[i]          # gone from the exchange: half is lost
                continue
            p['g']=0;x=None
            if O[i,t]<=p['s']:x=O[i,t]
            elif L[i,t]<=p['s']:x=p['s']
            elif t-p['t']>=120:x=C[i,t]
            if x is not None:cash+=p['q']*x*(1-.00175);R.append((t,(x*(1-.00175)-p['e']*1.00175)/p['r']));del pos[i];continue
            last[i]=C[i,t]
            if C[i,t]>p['top']:p['top']=C[i,t]
            p['s']=max(p['s'],p['top']-3*AT[i,t])
        v=cash+sum(p['q']*last[i] for i,p in pos.items());eq[t]=v
        if t+1<T:
            u=[i for i in np.where(M[:,t])[0] if i not in pos and not np.isnan(O[i,t+1])];u=sorted(u,key=(lambda i:-np.nan_to_num(X12[i,t],nan=-9)) if seed is None else (lambda i:g.random()))
            for i in u[:max(0,min(new,mx-len(pos)))]:
                e=O[i,t+1];r=2*AT[i,t]
                if not .01<r/e<.25:continue
                q=min(risk*v/r,cap*v/e,cash/(e*1.00175))
                if q*e<.01*v:continue
                cash-=q*e*1.00175;pos[i]=dict(q=q,e=e,s=e-r,r=r,top=e,t=t,g=0);last[i]=e
                if not np.isnan(L[i,t+1]):pass
    return eq,R
cut=int(np.searchsorted(ds,'20220101'))
def rep(nm,eq,R):
    out=[]
    for a_,b_ in((260,cut),(cut,T-1)):
        y=(b_-a_)/248;e=eq[a_:b_+1];r=np.array([x for t,x in R if a_<=t<b_]);dd=(e/np.maximum.accumulate(e)-1).min();out.append(f"n{len(r):4d} win{100*(r>0).mean():3.0f}% pf{r[r>0].sum()/-r[r<0].sum():5.2f} yr{100*((e[-1]/e[0])**(1/y)-1):+5.1f}% dd{100*dd:5.1f}%")
    print(f"{nm:34s}",' | '.join(out),flush=True)
k=S.index;MO=Q==2;m,c,x,v=SG[k('minerv')],SG[k('connors')],SG[k('mom12')],SG[k('vcp')]
SETS={'A minerv':m,'A minerv, NIFTY 10>20':m&q1,'A minerv, NIFTY>200':m&up200,'B connors in momentum':c&MO,'B connors mom, 10>20':c&MO&q1,'C top30 monthly':x,'D vcp, side':v&(tr==1),'A+C':m|x,'A(>200)+B(mom,10>20)+C':(m&up200)|(c&MO&q1)|x,'turtle55':SG[k('turtle55')]}
for nm,M in SETS.items():rep(nm,*run(M))
print('random names from the same day-count');
for s in range(3):rep(f'random liquid {s}',*run(U&(np.random.default_rng(s).random(U.shape)<.02),seed=s))
print('NIFTY',[round(100*((n[b_]/n[a_])**(248/(b_-a_))-1),1) for a_,b_ in((260,cut),(cut,T-1))],[round(100*(n[a_:b_]/np.maximum.accumulate(n[a_:b_])-1).min(),1) for a_,b_ in((260,cut),(cut,T-1))])
for nm in('A minerv','C top30 monthly','A(>200)+B(mom,10>20)+C'):rep('20 names '+nm,*run(SETS[nm],mx=20))
