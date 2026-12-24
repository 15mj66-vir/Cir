import os, sys, pickle, glob, datetime as dt, numpy as np, math, concurrent.futures as cf, warnings; warnings.filterwarnings("ignore")
h='/home/claude/w'; sys.path.insert(0,'/home/claude/app'); import data as D, quant as Q, opt as OP
P=sorted(glob.glob(h+'/raw/*.pkl')); DAY=[os.path.basename(p)[:10] for p in P]; T=len(DAY); DD=[dt.date.fromisoformat(d) for d in DAY]; print(T,DAY[0],DAY[-1],flush=True)
Z=[pickle.load(open(p,'rb')) for p in P]; names=sorted({s for F,_ in Z for s in F})
YI={"NIFTY":"^NSEI","BANKNIFTY":"^NSEBANK","FINNIFTY":"NIFTY_FIN_SERVICE.NS","NIFTYNXT50":"^NSMIDCP"}
def get(s):
    p=f"{h}/px_{s.replace('&','_')}.pkl"
    if os.path.exists(p): return s,pickle.load(open(p,'rb'))
    for k in range(3):
        try: a=D.daily(YI.get(s,s+".NS"),"5y"); pickle.dump(a,open(p,'wb')); return s,a
        except Exception: pass
    return s,None
with cf.ThreadPoolExecutor(6) as ex: PX=dict(ex.map(get,names))
F={}
for s,a in PX.items():
    if a is None or len(a[0])<260: continue
    o,hi,lo,c=[np.array(x,float) for x in a[1:5]]; v=np.array(a[5],float) if len(a)>5 else np.ones(len(c)); f=Q.features(o,np.fmax(hi,np.fmax(o,c)),np.fmin(lo,np.fmin(o,c)),c,np.maximum(v,1)); f["ix"]={str(d)[:10]:i for i,d in enumerate(a[0])}
    n=len(c); f["HH"]=np.array([np.max(f["h"][max(0,i-20):i]) if i else hi[0] for i in range(n)]); f["LL"]=np.array([np.min(f["l"][max(0,i-20):i]) if i else lo[0] for i in range(n)]); f["lo5"]=np.array([np.min(f["l"][max(0,i-5):i]) if i else lo[0] for i in range(n)]); f["hi5"]=np.array([np.max(f["h"][max(0,i-5):i]) if i else hi[0] for i in range(n)]); F[s]=f
print(len(F),"of",len(names),"missing",[s for s in names if s not in F][:20],flush=True)
br={}
for d in DAY:
    a=[f["c"][f["ix"][d]]>f["e50"][f["ix"][d]] for f in F.values() if d in f["ix"]]; br[d]=float(np.mean(a)) if a else .5
def state(f,i):
    c,a=f["c"][i],f["atr"][i]; u=f["e20"][i]>f["e50"][i] and c>f["e200"][i]; w=f["e20"][i]<f["e50"][i] and c<f["e200"][i]; S=[]
    if c>f["HH"][i]: S.append(("UB" if u else "UB0",f["HH"][i],1))
    if c<f["LL"][i]: S.append(("DB" if w else "DB0",f["LL"][i],-1))
    if u and f["l"][i-1]<=f["e20"][i-1] and c>f["h"][i-1]: S.append(("UP",f["l"][i-1],1))
    if w and f["h"][i-1]>=f["e20"][i-1] and c<f["l"][i-1]: S.append(("DP",f["h"][i-1],-1))
    return S
SL=.015
def build(C,S,di,lot,kind):
    """kind buy: debit spread, gain >= 2x loss. kind sell: hedged credit spread, sold strike about 3% away on the safe side."""
    fee=94.4; best=None; cp=di if kind=="buy" else -di
    Ks=sorted(K for K,c in C if c==cp and abs(K/S-1)<(.08 if kind=="buy" else .14) and C[K,c][1]>=20)
    for K in Ks:
        for K2 in Ks:
            a,b=C[K,cp][0],C[K2,cp][0]
            if kind=="buy":
                w=(K2-K)*di
                if not .003*S<=w<=.06*S: continue
                net=a*(1+SL)-b*(1-SL); ml=net*lot+fee; mg=(w-net)*lot-fee
                if net<=0 or mg<2*ml: continue
                q=(round(abs(K-S)/S,3),-mg/ml,K,K2,net,ml,mg)
            else:
                w=(K-K2)*di; o=(S-K)*di/S
                if o<0 or not .008*S<=w<=.05*S: continue
                net=a*(1-SL)-b*(1+SL); mg=net*lot-fee; ml=(w-net)*lot+fee
                if net<=0 or mg<=0 or mg/ml<.2: continue
                q=(round(abs(o-.03),3),abs(w/S-.02),K,K2,net,ml,mg)
            if best is None or q[:2]<best[:2]: best=q
    return best
def trade(s,te,di,kind,lv):
    """opened at the close of day te; daily path of result in units of the largest loss, and the share's distance from the structure level"""
    Fo,Op=Z[te]; f=F[s]
    if s not in Op or s not in Fo: return None
    es=[e for e in Op[s] if (dt.date.fromisoformat(e)-DD[te]).days>=8]
    if not es: return None
    e=es[0]; C=Op[s][e]; S=Fo[s][0][4] or Fo[s][0][1]; lot=Fo[s][0][3]; b=build(C,S,di,lot,kind)
    if not b: return None
    _,_,K,K2,net,ml,mg=b; cp=di if kind=="buy" else -di; path=[]; tr=lv; E=dt.date.fromisoformat(e); Ty=(E-DD[te]).days/365
    try:
        iv=OP.iv(C[K,cp][0],S,K,Ty,cp) or .3; be=(K+di*ml/lot) if kind=="buy" else (K-di*mg/lot); d2=(math.log(S/be)-.5*iv*iv*Ty)/(iv*Ty**.5); pu=.5*(1+math.erf(d2/2**.5)); pop=pu if di>0 else 1-pu
    except Exception: pop=None
    for j in range(te+1,T):
        left=(E-DD[j]).days
        if left<0: break
        x=Z[j][1].get(s,{}).get(e) or {}; a1,b1=x.get((K,cp)),x.get((K2,cp)); k=f["ix"].get(DAY[j])
        if not a1 or not b1 or k is None: continue
        v=(a1[0]*(1-SL)-b1[0]*(1+SL)-net) if kind=="buy" else (net-a1[0]*(1+SL)+b1[0]*(1-SL)); z=f["lo5"][k] if di>0 else f["hi5"][k]; tr=(max(tr,z) if di>0 else min(tr,z)); path.append((max((v*lot-47.2)/ml,-1.05),(f["c"][k]-lv)*di/f["atr"][k],left,j,(f["c"][k]-tr)*di/f["atr"][k]))
    return dict(ml=ml,rr=mg/ml,pop=pop,path=path) if path else None
R=[]
for t in range(1,T-1):
    d=DAY[t]
    for s,f in F.items():
        i=f["ix"].get(d)
        if i is None or i<210: continue
        old={x[0] for x in state(f,i-1)}
        for st,lv,dn in state(f,i):
            if st in old: continue
            for kind in ("buy",):
                for side in (dn,-dn):
                    r=trade(s,t,side,kind,lv)
                    if not r: continue
                    rv=None
                    if side==dn:
                        b=next((x for x in r["path"] if x[1]<0),None)
                        if b: rv=trade(s,b[3],-dn,kind,lv)
                    r.update(st=st,s=s,d=d,di=side,w=side==dn,k=kind,br=br[d],vr=float(f["vr"][i]),t=int(np.sign(f["e20"][i]-f["e50"][i])),rv=rv); R.append(r)
pickle.dump(R,open(h+'/R2.pkl','wb')); print(len(R),"trades")
