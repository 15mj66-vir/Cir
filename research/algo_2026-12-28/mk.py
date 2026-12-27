"""The 26 price setups of algom.py on daily candles, Jan 2015 to 24 Dec 2026 (Yahoo; world futures in rupees for commodities), after costs: index future 0.04% both ways, share future 0.08%, commodity 0.12%. The shares are large names of today, so buying looks a little better than it was."""
import sys,os,json,glob,pickle,datetime as dt,numpy as np
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"../.."));import algom as M
W="/home/claude/w/";P=["2015-01-01","2021-01-01","2027-01-01"]
def bars(y):
    j=json.load(open(W+f"y_{y}.json"))["chart"]["result"][0];q=j["indicators"]["quote"][0];a=(j["indicators"].get("adjclose") or [{}])[0].get("adjclose") or q["close"];R=[]
    for i,t in enumerate(j["timestamp"]):
        z=[q[k][i] for k in("open","high","low","close")]
        if None in z or min(z)<=0 or a[i] is None: continue
        f=a[i]/z[3];R.append((dt.datetime.fromtimestamp(t,dt.timezone(dt.timedelta(hours=5.5))).date().isoformat(),*[x*f for x in z],q["volume"][i] or 0))
    return [r[0] for r in R],np.array([r[1:] for r in R],float).T
def st(v):
    r=np.array([x[1] for x in v],float);n=len(r)
    if n<5:return dict(n=n)
    m={};[m.setdefault(x[0][:7],[]).append(x[1]) for x in v];w=np.array([np.mean(a) for a in m.values()]);l=-r[r<0].sum();return dict(n=n,win=int(round(100*(r>0).mean())),avg=round(float(r.mean()),3),pf=round(float(r[r>0].sum()/l),2) if l>0 else 9.,t=round(float(w.mean()/max(w.std(ddof=1),1e-9)*len(w)**.5),1),rr=round(float(r[r>0].mean()/max(-r[r<=0].mean(),1e-9)),1) if (r>0).any() and (r<=0).any() else 0)
if __name__=="__main__":
    fx=dict(zip(*(lambda d,x:(d,x[3]))(*bars("INR=X"))));G=dict(IX=["^NSEI","^NSEBANK","^BSESN"],MC=["GC=F","SI=F","CL=F","NG=F","HG=F"],EQ=sorted(os.path.basename(f)[2:-5] for f in glob.glob(W+"y_*.NS.json") if "FIN_SERV" not in f and "MID_SEL" not in f));C=dict(IX=.0004,MC=.0012,EQ=.0008);O={}
    for g,N in G.items():
        for y in N:
            d,x=bars(y)
            if g=="MC":
                k=[];last=None
                for q in d: last=fx.get(q,last);k.append(last or 63.)
                x[:4]*=np.array(k)
            for (k,s),v in M.run(*x,C[g]).items():
                O.setdefault((g,k,s),[]).extend((d[i],r,y) for i,_,r in v if d[i]>=P[0])
    pickle.dump(O,open(W+"mk.pkl","wb"));E={}
    for (g,k,s),v in O.items(): a,b=st([x for x in v if x[0]<P[1]]),st([x for x in v if x[0]>=P[1]]);E.setdefault(g,{})[f"{k}{'+' if s>0 else '-'}"]=dict(a=a,b=b,ok=bool(a["n"]>=25 and b["n"]>=25 and a["avg"]>0 and b["avg"]>0 and a["pf"]>=1.15 and b["pf"]>=1.15 and a["t"]>=1.3 and b["t"]>=1.3))
    json.dump(E,open(W+"mk.json","w"))
    for g in E:
        R=sorted(E[g].items(),key=lambda r:-min(r[1]["a"].get("t",-9),r[1]["b"].get("t",-9)));print(g,sum(r["ok"] for _,r in R));[print("  ",k,M.SET[k[:-1]][0],r["a"],r["b"],r["ok"]) for k,r in R[:9]]
