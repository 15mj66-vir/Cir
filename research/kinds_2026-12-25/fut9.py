import re,pickle,glob,os,sys,numpy as np,collections
src=open('bt6.py').read(); a=src.index("def state(f,i):"); b=src.index("SL=.015"); sys.path.insert(0,'/home/claude/cir'); import quant as Q
exec(src[a:b]); COST=.0015; RW=[]
raw=pickle.load(open(sorted(glob.glob('raw/*.pkl'))[-1],'rb'))[0]; LOT={s:v[0][3] for s,v in raw.items()}
F={}
for s in LOT:
    p=f"px_{s.replace('&','_')}.pkl"
    if not os.path.exists(p): continue
    A=pickle.load(open(p,'rb'))
    if A is None or len(A[0])<260: continue
    o,hi,lo,c=[np.array(x,float) for x in A[1:5]]; v=np.array(A[5],float) if len(A)>5 else np.ones(len(c)); f=Q.features(o,np.fmax(hi,np.fmax(o,c)),np.fmin(lo,np.fmin(o,c)),c,np.maximum(v,1)); n=len(c)
    f["HH"]=np.array([np.max(f["h"][max(0,i-20):i]) if i else hi[0] for i in range(n)]); f["LL"]=np.array([np.min(f["l"][max(0,i-20):i]) if i else lo[0] for i in range(n)]); f["d"]=[str(x)[:10] for x in A[0]]; F[s]=f
N=F["NIFTY"]; NU={d:(N["c"][i]>N["e20"][i]) for i,d in enumerate(N["d"])}
ab=collections.defaultdict(list)
for s,f in F.items():
    for i,d in enumerate(f["d"]): ab[d].append(f["c"][i]>f["e50"][i])
BR={d:np.mean(v) for d,v in ab.items()}
def go(f,i,L,di,tg,mx):
    o,h,l,c=f["o"],f["h"],f["l"],f["c"]; e=c[i]; at=f["atr"][i]; st=L-di*at; per=(e-st)*di
    if per<.5*at: per=.5*at; st=e-di*per
    if per>3*at: return None
    k=COST*e/per; best=e
    for j in range(i+1,min(i+mx+1,len(c))):
        op=o[j]
        if (op-st)*di<=0: return (op-e)*di/per-k,per
        if tg and (op-e)*di>=tg*per: return (op-e)*di/per-k,per
        if ((l[j] if di>0 else h[j])-st)*di<=0: return (st-e)*di/per-k,per
        if tg and ((h[j] if di>0 else l[j])-e)*di>=tg*per: return tg-k,per
        best=max(best*di,(h[j] if di>0 else l[j])*di)*di
        if not tg: st=max(st*di,(best-di*2.5*at)*di)*di
    j=min(i+mx,len(c)-1); return (c[j]-e)*di/per-k,per
T=[]
for s,f in F.items():
    for i in range(210,len(f["c"])-1):
        for nm,L,di in state(f,i):
            for tg in (.5,.75,1,1.5,2,3,0):
                r=go(f,i,L,di,tg,20 if tg else 40)
                if r: T.append((f["d"][i],s,nm,di,tg,r[0],r[1]*LOT[s],NU.get(f["d"][i]),BR[f["d"][i]],(f["c"][i]>f["e50"][i])==(di>0)))
pickle.dump(T,open('F9.pkl','wb')); d=np.array([x[0] for x in T]); nm=np.array([x[2] for x in T]); di=np.array([x[3] for x in T]); tg=np.array([x[4] for x in T]); r=np.array([x[5] for x in T]); rs=np.array([x[6] for x in T]); nu=np.array([bool(x[7]) for x in T]); br=np.array([x[8] for x in T]); print(len(T),min(d),max(d),"lot risk<=10k:",(rs<=1e4).mean())
P=("2020","2023-07","2025-01","2026-01","2027")
for q in sorted(set(zip(nm,di)),key=str):
    for g in (.5,.75,1,1.5,2,3,0):
        for lab,m2 in (("sab",True),("nifty saath",nu==(di>0)),("breadth>50",br>.5),("breadth<50",br<=.5)):
            m=(nm==q[0])&(tg==g)&m2
            if m.sum()<100: continue
            v=r[m]; z=[v[(d[m]>=a)&(d[m]<b)] for a,b in zip(P,P[1:])]; ok=all(len(y)>20 and y.mean()>0 for y in z)
            if ok or (g in(1,2) and lab=="sab"): print(f"{q[0][:28]:28} {q[1]:+d} T{g:<4} {lab:11} n{m.sum():5} win{100*(v>0).mean():3.0f} avg{v.mean():+.3f} pf{v[v>0].sum()/-v[v<=0].sum():.2f} |"," ".join(f"{y.mean():+.2f}" for y in z),"OK" if ok else "",f"fit{100*(rs[m]<=1e4).mean():.0f}%")
