import numpy as np,collections,pickle
exec(open('fut9.py').read().split("T=[]")[0].split("ab=collections")[0])
c,a,b=N["c"],N["e20"],N["e50"]; REG={d:"UP" if c[i]>a[i]>b[i] else "DOWN" if c[i]<a[i]<b[i] else "SIDE" for i,d in enumerate(N["d"])}
z=np.load('R7.npz'); m=z["k"]=="condor"; x=z["x"][m]; ml=z["ml"][m]; Y=z["Y"][m]; s=z["s"][m]; X=z["X"][m]; FE=list(z["FE"]); print(FE); rr=X[:,FE.index("rr")]; co=X[:,FE.index("cost")]; dte=X[:,FE.index("dte")]; iv=X[:,FE.index("iv")]; hv=X[:,FE.index("atrp")]*16; reg=np.array([REG.get(str(y),"?") for y in Y]); mo=np.array([str(y)[:7] for y in Y])
def sh(n,q):
    if q.sum()<80: print(n,q.sum()); return
    v=x[q]; P=("2024-07","2025-05","2026-01","2027"); w=[v[(Y[q]>=a)&(Y[q]<b)] for a,b in zip(P,P[1:])]; mm=[v[mo[q]==k].mean() for k in sorted(set(mo[q]))]; print(f"{n:28} n{q.sum():6} win{100*(v>0).mean():3.0f} avg{v.mean():+.3f} pf{v[v>0].sum()/-v[v<=0].sum():.2f} rr{np.median(rr[q]):.2f} |"," ".join(f"{u.mean():+.2f}" if len(u) else "-" for u in w),f"months+ {sum(k>0 for k in mm)}/{len(mm)} Rs{(v*ml[q]).mean():+.0f}")
for r in("UP","SIDE","DOWN"): sh(r,reg==r)
U=reg=="UP"
for cap in (2000,3000,5000,7000,10000): sh(f"UP ml<={cap}",U&(ml<=cap))
for a,b in ((0,.1),(.1,.2),(.2,.3),(.3,1)): sh(f"UP cost {a}-{b}",U&(co>a)&(co<=b)&(ml<=1e4))
for k in (.8,1,1.2): sh(f"UP iv>{k}hv",U&(iv>k*hv)&(ml<=1e4))
for a,b in ((8,14),(15,21),(22,45)): sh(f"UP dte{a}-{b}",U&(dte>=a)&(dte<=b)&(ml<=1e4))
# account: 2 a day, 12 open, random order of names, held to about the real exit (assumed to the day before expiry)
import datetime as dt
D=sorted(set(Y)); ix={d:i for i,d in enumerate(D)}
for cap,cm in ((3000,.5),(5000,.2),(5000,.3),(7000,.2),(10000,.2)):
    for r in ("UP",None):
        q=np.where((ml<=cap)&(co<=cm)&((reg==r) if r else True))[0]; by=collections.defaultdict(list); [by[Y[i]].append(i) for i in q]; T=[]
        for seed in range(7):
            g=np.random.default_rng(seed); op={}; pl=[]
            for d in D:
                do=dt.date.fromisoformat(str(d)).toordinal(); op={k:v for k,v in op.items() if v>do}; n=0
                for i in g.permutation(by.get(d,[])):
                    if n>=2 or len(op)>=12: break
                    if s[i] in op: continue
                    op[s[i]]=do+dte[i]-1; n+=1; pl.append((d,x[i]*ml[i]))
            v=np.array([p for _,p in pl]); e=np.cumsum(v); yr=collections.Counter(); [yr.update({str(d)[:4]:p}) for d,p in pl]; T.append((len(v),e[-1],(np.maximum.accumulate(np.r_[0,e])-np.r_[0,e]).max(),100*(v>0).mean(),yr["2024"],yr["2025"],yr["2026"]))
        t=np.mean(T,0); print("acct cap",cap,cm,r,"n%d pnl%+d dd%d win%d | 2024%+d 2025%+d 2026%+d"%tuple(t),"range",round(min(k[1] for k in T)),round(max(k[1] for k in T)))
