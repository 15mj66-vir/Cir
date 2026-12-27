"""The rows that choose among others (walk-forward: every month from the record before it) and the three that need many names. Then algo_ev.json: the record of all 135 rows and of the 26 setups, and algo_hist.npz: the last 300 days of measures for the live screen."""
import pickle,json,os,sys,glob,datetime as dt,numpy as np,warnings; warnings.filterwarnings("ignore")
import bt,look; from look import st,IX,T,CUT; import algor as AR, algog as G, algom as M
W=bt.W; X=[x for s in IX for x in T[s]]; mon=lambda y,m:f"{y}-{m:02d}-01"; MS=[mon(y,m) for y in range(2020,2027) for m in range(1,13)]
def score(v):
    r={};[r.setdefault(x[3][:7],[]).append(x[4]) for x in v]; w=np.array([np.mean(a) for a in r.values()]); return w.mean()/max(w.std(ddof=1),1e-9)*len(w)**.5 if len(v)>=20 and len(w)>4 else -9
def pick(ids,top=1,recent=False,regime=False):
    O,last=[],None; B={i:sorted([x for x in X if x[0]==i],key=lambda x:x[3]) for i in ids}
    for a,b in zip(MS,MS[1:]+["2027-01-01"]):
        c=(dt.date.fromisoformat(a)-dt.timedelta(365)).isoformat() if recent else "2000"
        P={i:[x for x in v if c<=x[3]<a] for i,v in B.items()}
        if regime:
            K={}
            for g in {x[10] for v in P.values() for x in v}:
                s=sorted(((score([x for x in v if x[10]==g]),i) for i,v in P.items()),reverse=True)[:top]; K[g]=[i for z,i in s if z>.5]
            O+=[x for i,v in B.items() for x in v if a<=x[2]<b and i in K.get(x[10],[])]; last={str(k):v for k,v in K.items()}
        else:
            s=[(z,i) for z,i in sorted(((score(v),i) for i,v in P.items()),reverse=True)[:top] if z>.5]; O+=[x for i in [i for _,i in s] for x in B[i] if a<=x[2]<b]; last=[[i,round(float(z),1)] for z,i in s]
    return O,last
L={}; al=[i for i,r in AR.A.items() if r["kind"]=="algo" and all(x[7] for x in X if x[0]==i)]
for no,r in AR.A.items():
    if r["kind"]!="learn": continue
    ids=r.get("of") or al; O,now=pick(ids,r.get("top",1),r.get("recent",False),no in(121,135)); L[no]=dict(v=O,now=now)
# --- many names at once ---
def ends(b,d0="2018-02-01"):
    R=[];used=set()
    for d in b.days:
        n,m,f,_=b.exps(d)
        if m and m not in used and 20<=(m-d).days<=32 and d.isoformat()>d0:
            used.add(m); x=[u for u in b.days if u>d and (m-u).days<=5 and u<m]
            if x: R.append((d,x[0],m))
    return R
def unit(b,d,x,e,what):
    c,k=b.ch(d,e),b.ch(x,e)
    if not c or not k: return None
    P=G.place(what,c,None)
    if not P: return None
    ix=b.s in bt.LOT; co=(lambda p,S:max(.00001*S,.005*p)+.0011*p) if ix else (lambda p,S:max(.0001*S,.015*p)+.0011*p); g=0
    for l in P: q=k.px(l["K"],l["cp"]); g+=l["q"]*(q-l["p"])-co(l["p"],c.S)-co(q,k.S)
    return g/c.S,c.atm
N=bt.Book("NIFTY"); BK=bt.Book("BANKNIFTY"); S10={s:bt.Book(s) for s in "HDFCBANK ICICIBANK RELIANCE INFY BHARTIARTL LT ITC TCS AXISBANK SBIN".split()}; D=[];H=[]
for d,x,e in ends(N):
    a=unit(N,d,x,e,G.fly()); s=[u for u in(unit(b,d,x,e,G.strad()) if d in b.D and x in b.D and .8<b.C.get(x,0)/b.C.get(d,1)<1.25 else None for b in S10.values()) if u]
    if not a or len(s)<7: continue
    q=(a[1]/np.mean([u[1] for u in s]))**2; k=a[1]/np.mean([u[1] for u in s]); r=(a[0]+k*np.mean([u[0] for u in s]))/.05; z=(q-np.mean(H[-12:]))/max(np.std(H[-12:]),1e-6) if len(H)>=12 else 0; H.append(q); D.append((102,"NIFTY",d.isoformat(),x.isoformat(),r,round(r*.05*26000*65),0,True,"t",0,(0,0,0),z))
L[102]=dict(v=D); L[103]=dict(v=[x for x in D if x[11]>1]); ha,Ha,_=bt.hist("NIFTY"); hb,Hb,_=bt.hist("BANKNIFTY"); ib=dict(zip(hb,Hb["iv"])); dd=[d for d in ha if d in ib]; sp=np.array([ib[d]-v for d,v in zip(ha,Ha["iv"]) if d in ib]); zz=G.zs(sp,60); P=[];j=0
for i in range(60,len(dd)-9):
    if i<j or abs(zz[i-1])<1.5: continue
    k=next((u for u in range(i+1,i+8) if zz[u]*np.sign(zz[i-1])<.3),i+7); d,x=dd[i],dd[k]; e=N.exps(d)[1]; e2=BK.exps(d)[1]
    if (e-x).days<2 or (e2-x).days<2: continue
    A,B=(BK,N) if zz[i-1]>0 else (N,BK); a=unit(A,d,x,e2 if A is BK else e,G.fly()); b=unit(B,d,x,e if B is N else e2,G.strad())
    if a and b: r=(a[0]+b[0])/.04; P.append((106,"NIFTY",d.isoformat(),x.isoformat(),r,round(r*.04*26000*65),0,True,"t",0,(0,0,0))); j=k+1
L[106]=dict(v=P)
def rec(v):
    a,b=st([x for x in v if x[2]<CUT]),st([x for x in v if x[2]>=CUT]); f=lambda z:{k:(float(q) if isinstance(q,(float,np.floating)) else int(q)) for k,q in z.items()}; a,b=f(a),f(b); y={}
    for x in v: y.setdefault(x[2][:4],[]).append(x[4])
    good=lambda z,n:z["n"]>=n and z["avg"]>0 and z.get("rs",0)>0 and z["pf"]>=1.1 and z["t"]>=1.3; return dict(a=a,b=b,y={k:round(float(np.mean(q)),3) for k,q in y.items()},ok=bool(good(a,25) and good(b,25)))
E={}
for no in AR.A:
    e={}
    for g,Nm in(("N",["NIFTY"]),("S",["SENSEX"]),("I",IX),("E",[s for s in T if s not in IX])):
        v=L[no]["v"] if no in L and g=="I" else [x for s in Nm for x in T[s] if x[0]==no] if no not in L else []
        if v: e[g]=rec(v)
    if no in L and L[no].get("now") is not None: e["now"]=L[no]["now"]
    if e: E[no]=e
RG={}          # by the state of the market on the day of entry: trend, IV above the middle of its year, range squeezed
for x in X: RG.setdefault(",".join(map(str,x[10])),{}).setdefault(x[0],[]).append(x)
def few(v): a,b=[[x[4] for x in v if (x[2]<CUT)==h] for h in(True,False)]; return [len(v),int(round(100*np.mean([x[4]>0 for x in v]))),*(round(float(np.mean(q)),3) if len(q)>=10 else None for q in(a,b)),int(round(np.mean([x[5] for x in v]))),round(float(score(v)),1)]
RG={g:{str(n):few(v) for n,v in t.items() if len(v)>=20} for g,t in RG.items()}; RD={g:round(len({x[2] for v in [t for t in X if ",".join(map(str,t[10]))==g] for x in [v]})) for g in RG}
CP=[x for s in IX for x in pickle.load(open(W+f"c_{s}.pkl","rb"))]; CE={}
for no in {x[0] for x in CP}: CE[no]=rec([x for x in CP if x[0]==no])
mk=json.load(open(W+"mk.json")); base={}
import mk as MK; rng=np.random.default_rng(5); fx=dict(zip(*(lambda d,x:(d,x[3]))(*MK.bars("INR=X"))))
for g,Nm,co in(("IX",["^NSEI","^NSEBANK","^BSESN"],.0004),("MC",["GC=F","SI=F","CL=F","NG=F","HG=F"],.0012),("EQ",[os.path.basename(f)[2:-5] for f in glob.glob(W+"y_*.NS.json")][:58],.0008)):
    R={1:[[],[]],-1:[[],[]]}
    for y in Nm:
        if "MID_SEL" in y or "FIN_SERV" in y: continue
        d,x=MK.bars(y)
        if g=="MC":
            k=[];last=None
            for q in d: last=fx.get(q,last);k.append(last or 63.)
            x[:4]*=np.array(k)
        real=M.signals
        def fake(o,h,l,c,v=None): Z,a,m=real(o,h,l,c,v); return {k:np.where(rng.random(len(c))<.08,1,np.where(rng.random(len(c))<.08,-1,0)) for k in Z},a,m
        M.signals=fake; full=M.SET; M.SET={k:full[k] for k in("d20","rsi2","ema","st","mom","gap")}
        for (k,s),v in M.run(*x,co).items():
            if k!="rsi2": [R[s][d[i]>="2021"].append(r) for i,_,r in v if d[i]>="2015"]
        M.signals=real; M.SET=full
    base[g]={("+" if s>0 else "-"):[round(float(np.mean(q)),3) for q in v] for s,v in R.items()}
w={t:{str(k):[[round(c,5) for c in q] for q in v] for k,v in pickle.load(open(W+f"w_{t}.pkl","rb")).items() if k>=2026} for t in("ix","st")}
json.dump(dict(a="2018-01",b="2026-12-24",cut=CUT,n=sum(len(v) for v in T.values()),E=E,rg=RG,cap={str(k):dict(a=v["a"],b=v["b"],ok=v["ok"]) for k,v in CE.items()},mk=mk,base=base,w=w,names=[len(IX),len(T)-len(IX)]),open("../../algo_ev.json","w"),ensure_ascii=False,separators=(",",":"))
H={}
for s in list(T):
    d,h,_=bt.hist(s); H["d_"+s]=np.array([x.toordinal() for x in d[-300:]],np.int32); H["x_"+s]=np.stack([h[k][-300:] for k in G.KEYS]).astype(np.float32)
np.savez_compressed("../../algo_hist.npz",**H)
print("base",base); print("cap ok",[k for k,v in CE.items() if v["ok"]]); print({g:sorted(((v[5],n,v[:4]) for n,v in t.items() if v[2] and v[3] and min(v[2],v[3])>0),reverse=True)[:3] for g,t in RG.items()}); print("ok",[(n,g) for n,e in E.items() for g in "NSIE" if e.get(g,{}).get("ok")]); [print(n,AR.A[n]["n"],E[n]["I"]["a"],E[n]["I"]["b"],str(E[n].get("now"))[:150]) for n in sorted(L) if n in E and "I" in E[n]]; print(os.path.getsize("../../algo_ev.json"),os.path.getsize("../../algo_hist.npz"))
