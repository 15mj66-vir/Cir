import pickle,glob,os,numpy as np,datetime as dt,pandas as pd,collections,sys
def ev(A,name,hour):
    t,o,h,l,c,v=A.T; n=len(c); out=[]
    if n<1000: return out
    pc=np.r_[c[0],c[:-1]]; tr=np.maximum(h-l,np.maximum(abs(h-pc),abs(l-pc))); at=pd.Series(tr).ewm(alpha=1/14,adjust=False).mean().values; vm=pd.Series(v).rolling(20).mean().shift(1).values; e200=pd.Series(c).ewm(span=200).mean().values
    base=pd.Series(tr).rolling(400).mean().values      # the usual candle, so a quiet spell counts as quiet
    for L in ((200,300,500) if hour else (200,300,500)):
        HH=pd.Series(h).rolling(L).max().shift(1).values; LL=pd.Series(l).rolling(L).min().shift(1).values; w=(HH-LL)/base; pr=pd.Series(w).rolling(400 if hour else 200).rank(pct=True).values; last=-99
        for i in range(L+401 if hour else L+201,n-2):
            up=c[i]>HH[i]; dn=c[i]<LL[i]
            if not(up or dn) or i<last+5: continue
            last=i; di=1 if up else -1; e=o[i+1]; a=at[i]; lv=HH[i] if up else LL[i]; cls=0 if pr[i]<=.1 else 1 if pr[i]<=.3 else 2 if pr[i]>.5 else 3
            if cls==3: continue
            H=min(n-1,i+1+(105 if hour else 40)); fast=(np.max(h[i+1:min(n,i+36)])-e if up else e-np.min(l[i+1:min(n,i+36)]))/base[i]; adv=(e-np.min(l[i+1:min(n,i+36)]) if up else np.max(h[i+1:min(n,i+36)])-e)/base[i]
            res=[]
            for st0,tr_,tg in ((lv-di*a,3,0),((HH[i]+LL[i])/2,4,0),(lv-di*a,0,2),(lv-di*a,0,1)):
                st=st0; per=(e-st)*di
                if per<.6*a: per=.6*a; st=e-di*per
                best=e; g=None
                for j in range(i+1,H+1):
                    if j>i+1 and (o[j]-st)*di<=0: g=(o[j]-e)*di; break
                    if ((l[j] if up else h[j])-st)*di<=0: g=(st-e)*di; break
                    if tg and ((h[j] if up else l[j])-e)*di>=tg*per: g=tg*per; break
                    best=max(best*di,(h[j] if up else l[j])*di)*di
                    if tr_: st=max(st*di,(best-di*tr_*a)*di)*di
                if g is None: g=(c[H]-e)*di
                res.append((g-.0015*e)/per)
            out.append((t[i],name,L,di,cls,v[i]>1.5*(vm[i] or 1e18),(c[i]-e200[i])*di>0,fast,adv,*res))
    return out
R={"h":[],"d":[]}
for p in glob.glob('h1/*.pkl'): R["h"]+=ev(pickle.load(open(p,'rb')),os.path.basename(p)[:-4],True)
for p in glob.glob('px_*.pkl'):
    a=pickle.load(open(p,'rb'))
    if a is None or len(a)<6: continue
    T=np.array([dt.datetime.combine(d if isinstance(d,dt.date) else dt.date.fromisoformat(str(d)[:10]),dt.time()).timestamp() for d in a[0]]); R["d"]+=ev(np.c_[T,a[1],np.fmax(a[2],np.fmax(a[1],a[4])),np.fmin(a[3],np.fmin(a[1],a[4])),a[4],a[5]].astype(float),os.path.basename(p)[3:-4],False)
pickle.dump(R,open('spring2.pkl','wb'))
N=["stop1A trail3","stop mid trail4","1:2","1:1"]; C=["SPRING(tightest 10%)","tight 10-30%","not tight"]
for z in "hd":
    A=R[z]; y=np.array([dt.datetime.fromtimestamp(r[0]).year for r in A]); M=np.array([r[2:] for r in A],float); print("\n###", "HOURLY" if z=="h" else "DAILY",len(A))
    for L in sorted(set(M[:,0])):
        for di in (1,-1):
            for cl in (0,1,2):
                for vol in (None,1):
                    m=(M[:,0]==L)&(M[:,1]==di)&(M[:,2]==cl)&((M[:,3]==1) if vol else True)
                    if m.sum()<60 or cl and vol: continue
                    s=f"L{L:3.0f} {'UP  ' if di>0 else 'DOWN'} {C[cl]:21}{'+vol' if vol else '    '} n{m.sum():5} run {np.mean(M[m,5]):.1f} against {np.mean(M[m,6]):.1f} |"
                    for k in range(4): x=M[m,7+k]; s+=f" {N[k]}: win{100*(x>0).mean():.0f} avg{x.mean():+.2f} ["+" ".join(f"{x[y[m]==q].mean():+.2f}" for q in sorted(set(y[m])) if (y[m]==q).sum()>9)+"]"
                    print(s)
