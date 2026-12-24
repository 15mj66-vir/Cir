"""Compression as the owner describes it: no fixed number of candles. A box is measured by its SIZE (height, in usual daily moves) and by its TIME (how long the price has stayed inside), then the first close outside it."""
import pickle,glob,os,numpy as np,datetime as dt,pandas as pd,multiprocessing as mp
def ev(p):
    A=pickle.load(open(p,'rb')); t,o,h,l,c,v=A.T; n=len(c); out=[]
    if n<1500: return out
    pc=np.r_[c[0],c[:-1]]; tr=np.maximum(h-l,np.maximum(abs(h-pc),abs(l-pc))); at=pd.Series(tr).ewm(alpha=1/14,adjust=False).mean().values; day=np.array([int((x+19800)//86400) for x in t]); vm=pd.Series(v).rolling(20).mean().shift(1).values
    g=pd.DataFrame(dict(d=day,h=h,l=l,c=c)).groupby("d").agg(h=("h","max"),l=("l","min"),c=("c","last")); q=g.c.shift(1).fillna(g.c); DR=pd.Series(np.maximum(g.h-g.l,np.maximum(abs(g.h-q),abs(g.l-q)))).rolling(60,min_periods=30).mean().shift(1); da=DR.reindex(day).values
    for W in (2.,3.,4.5):          # height of the box, in usual daily moves
        last=-9
        for i in range(500,n-2):
            if i<=last or not da[i]>0: continue
            hi,lo=h[i-1],l[i-1]; k=i-1
            while k>0:          # as far back as the price fits in the box, with no limit
                a,b=max(hi,h[k-1]),min(lo,l[k-1])
                if a-b>W*da[i]: break
                hi,lo=a,b; k-=1
            B=i-k; up=c[i]>hi; dn=c[i]<lo
            if B<10 or not(up or dn) or hi-lo<.6*W*da[i]: continue
            last=i+2; di=1 if up else -1; e=o[i+1]; a=at[i]; lv=hi if up else lo; days=day[i]-day[k]; res=[]
            for st0,tl,mx in ((lv-di*a,3*a,140),((hi+lo)/2,1.5*da[i],280),(lv-di*.5*da[i],2*da[i],420)):
                per=(e-st0)*di; st=st0
                if per<.6*a: per=.6*a; st=e-di*per
                best=e; g_=None
                for j in range(i+1,min(n,i+1+mx)):
                    if j>i+1 and (o[j]-st)*di<=0: g_=(o[j]-e)*di; break
                    if ((l[j] if up else h[j])-st)*di<=0: g_=(st-e)*di; break
                    best=max(best*di,(h[j] if up else l[j])*di)*di; st=max(st*di,(best-di*tl)*di)*di
                if g_ is None: g_=(c[min(n-1,i+mx)]-e)*di
                res.append((g_-.0015*e)/per)
            out.append((t[i],di,W,days,v[i]>1.5*(vm[i] or 1e18),*res))
    return out
if __name__=="__main__":
    with mp.Pool(2) as P: R=[r for x in P.imap_unordered(ev,glob.glob('h1/*.pkl')) for r in x]
    M=np.array(R,float); pickle.dump(M,open('box.pkl','wb')); y=np.array([dt.datetime.fromtimestamp(x).year for x in M[:,0]]); dd=(M[:,0]//86400).astype(int); print(len(M)); N=["close stop, trail 3 candles","mid stop, trail 1.5 day","half-day stop, trail 2 days"]
    for di in (1,-1):
        for W in (2,3,4.5):
            for a,b in ((0,7),(7,15),(15,30),(30,60),(60,999)):
                for vol in (0,1):
                    q=(M[:,1]==di)&(M[:,2]==W)&(M[:,3]>=a)&(M[:,3]<b)&((M[:,4]==1) if vol else True)
                    if q.sum()<80: continue
                    s=f"{'UP  ' if di>0 else 'DOWN'} height {W} days {a:2}-{b:3} {'vol' if vol else '   '} n{q.sum():5} |"
                    for k in range(3): x=M[q,5+k]; m=pd.Series(x).groupby(dd[q]).mean(); s+=f" S{k}: {100*(x>0).mean():.0f}% {x.mean():+.2f} t{m.mean()/m.std()*len(m)**.5:+.1f} ["+" ".join(f"{x[y[q]==u].mean():+.2f}" for u in sorted(set(y[q])) if (y[q]==u).sum()>14)+"]"
                    print(s)
