"""The market cycle: trend with higher highs and higher lows (or the reverse), a fast leg, a rest of any length from 4 to 40 candles, then the next leg in the direction of the trend."""
import pickle,glob,os,numpy as np,datetime as dt,pandas as pd
def ev(A,name,mk):
    t,o,h,l,c,v=A.T; n=len(c); out=[]
    if n<400: return out
    pc=np.r_[c[0],c[:-1]]; tr=np.maximum(h-l,np.maximum(abs(h-pc),abs(l-pc))); at=pd.Series(tr).ewm(alpha=1/14,adjust=False).mean().values; S=pd.Series(c); e20=S.ewm(span=20).mean().values; e50=S.ewm(span=50).mean().values; e200=S.ewm(span=200).mean().values; vm=pd.Series(v).rolling(20).mean().shift(1).values; until=-1
    for i in range(260,n-2):
        if i<until: continue
        a=at[i]
        for di in (1,-1):
            if not ((e20[i]-e50[i])*di>0 and (e50[i]-e200[i])*di>0 and (c[i]-c[i-1])*di>0): continue
            X,Y=(h,l) if di>0 else (-l,-h); x=c[i]*di
            hit=None
            for B in range(4,41):          # the rest: the last B candles before this one, all below its top
                top=X[i-B:i].max(); bot=Y[i-B:i].min()
                if x<=top: break
                rg=top-bot
                if rg>3.2*a: break
                k=i-B; q=max(0,k-15); leg=top-Y[q:k+1].min()          # the fast leg that led into it
                old=X[max(0,k-60):q+1].max() if q>5 else 9e18; lowb=Y[max(0,k-60):q+1].min() if q>5 else 9e18
                if leg>=4*a and rg<=.5*leg and top>old and bot>lowb and tr[i-B:i][-max(3,B//2):].mean()<.9*tr[q:k+1].mean(): hit=(B,top,bot,leg,rg)
            if not hit: continue
            B,top,bot,leg,rg=hit; e=o[i+1]*di; st0=bot-.1*a; per=e-st0
            if per<=.4*a or per>4.5*a: continue
            res=[]
            for tg,trl,mx in ((1,0,60),(2,0,60),(3,0,80),(0,2.5,120),(0,4,160)):
                st=st0; best=e; g=None
                for j in range(i+1,min(n,i+1+mx)):
                    oj=o[j]*di
                    if j>i+1 and oj<=st: g=oj-e; break
                    if Y[j]<=st: g=st-e; break
                    if tg and X[j]-e>=tg*per: g=tg*per; break
                    best=max(best,X[j]); 
                    if trl: st=max(st,best-trl*a)
                if g is None: g=c[min(n-1,i+mx)]*di-e
                res.append((g-.0015*abs(e))/per)
            w=X[i+1:i+36].max()-e if len(X[i+1:i+36]) else 0; w2=e-Y[i+1:i+36].min(); out.append((t[i],name,di,B,v[i]>1.5*(vm[i] or 1e18),mk(t[i]),w/per,w2/per,*res)); until=i+3; break
    return out
F=pickle.load(open('px_NIFTY.pkl','rb')); nd=np.array([str(d)[:10] for d in F[0]]); nc=pd.Series(F[4]); a=nc.ewm(span=20).mean(); b=nc.ewm(span=50).mean(); reg={d:1 if x>p>q else -1 if x<p<q else 0 for d,x,p,q in zip(nd,nc,a,b)}; days=sorted(reg)
import bisect
def mk(ts): d=dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d"); i=bisect.bisect_left(days,d)-1; return reg[days[i]] if i>=0 else 0
import multiprocessing as mp
def one(p):
    a=pickle.load(open(p,'rb')); 
    if p.startswith('h1'): return "h",ev(a,p,mk)
    if a is None or len(a)<6: return "d",[]
    T=np.array([dt.datetime.combine(d if isinstance(d,dt.date) else dt.date.fromisoformat(str(d)[:10]),dt.time()).timestamp() for d in a[0]]); return "d",ev(np.c_[T,a[1],np.fmax(a[2],np.fmax(a[1],a[4])),np.fmin(a[3],np.fmin(a[1],a[4])),a[4],a[5]].astype(float),p,mk)
if __name__=="__main__":
    R={"h":[],"d":[]}
    with mp.Pool(2) as P:
        for k,x in P.imap_unordered(one,glob.glob('h1/*.pkl')+glob.glob('px_*.pkl')): R[k]+=x
    pickle.dump(R,open('cyc.pkl','wb')); N=["1:1","1:2","1:3","trail2.5","trail4"]
    for z in "hd":
        A=R[z]; M=np.array([r[2:] for r in A],float); y=np.array([dt.datetime.fromtimestamp(r[0]).year for r in A]); dd=np.array([dt.datetime.fromtimestamp(r[0]).date().toordinal() for r in A]); print("\n###","HOURLY" if z=="h" else "DAILY",len(A))
        for di in (1,-1):
            for lab,q in (("all",M[:,0]==di),("+NIFTY same",(M[:,0]==di)&(M[:,3]==di)),("+volume",(M[:,0]==di)&(M[:,2]==1)),("+vol+NIFTY",(M[:,0]==di)&(M[:,2]==1)&(M[:,3]==di)),("rest 4-8",(M[:,0]==di)&(M[:,1]<=8)),("rest 9-20",(M[:,0]==di)&(M[:,1]>8)&(M[:,1]<=20)),("rest 21-40",(M[:,0]==di)&(M[:,1]>20))):
                if q.sum()<60: continue
                s=f"{'UP  ' if di>0 else 'DOWN'} {lab:12} n{q.sum():5} |"
                for k in range(5):
                    x=M[q,6+k]; m=pd.Series(x).groupby(dd[q]).mean(); s+=f" {N[k]}: {100*(x>0).mean():.0f}% {x.mean():+.2f} t{m.mean()/m.std()*len(m)**.5:.1f} ["+" ".join(f"{x[y[q]==u].mean():+.2f}" for u in sorted(set(y[q])) if (y[q]==u).sum()>14)+"]"
                print(s)
