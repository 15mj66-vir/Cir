import os, sys, pickle, glob, datetime as dt, numpy as np, concurrent.futures as cf, warnings; warnings.filterwarnings("ignore")
h='/home/claude/w'; sys.path.insert(0,'/home/claude/cir'); import data as D, quant as Q
P=sorted(glob.glob(h+'/raw/*.pkl')); DAY=[os.path.basename(p)[:10] for p in P]; T=len(DAY); print(T,DAY[0],DAY[-1],flush=True)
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
    n=len(c); f["HH"]=np.array([np.max(f["h"][max(0,i-20):i]) if i else hi[0] for i in range(n)]); f["LL"]=np.array([np.min(f["l"][max(0,i-20):i]) if i else lo[0] for i in range(n)]); F[s]=f
print(len(F),"of",len(names),"names; missing",[s for s in names if s not in F][:20],flush=True)
N=F["NIFTY"]; br={}
for d in DAY:
    a=[f["c"][f["ix"][d]]>f["e50"][f["ix"][d]] for f in F.values() if d in f["ix"]]; br[d]=float(np.mean(a)) if a else .5
def state(f,i):
    """The five setups, both directions. Everything is known at the close of day i. (name, level, direction)"""
    if i<140: return []
    c,o,h,l,a=f["c"],f["o"],f["h"],f["l"],f["atr"][i]; S=[]; up=c[i]>f["e200"][i] and f["e20"][i]>f["e50"][i]; dn=c[i]<f["e200"][i] and f["e20"][i]<f["e50"][i]; HH,LL=f["HH"][i],f["LL"][i]; vr=f["vr"][i]; pos=(c[i]-l[i])/max(h[i]-l[i],1e-9)
    sq=np.min(f["sq"][i-4:i])<=np.min(f["sq"][i-120:i-4])*1.05; h10,l10=np.max(h[i-10:i]),np.min(l[i-10:i]); tight=(h10-l10)<4*a
    if sq and tight and c[i]>h10: S.append(("कंप्रेशन से ऊपर",h10,1))
    if sq and tight and c[i]<l10: S.append(("कंप्रेशन से नीचे",l10,-1))
    if c[i]>HH and vr>1.5 and pos>.7: S.append(("ब्रेकआउट, volume के साथ",HH,1))
    if c[i]<LL and vr>1.5 and pos<.3: S.append(("ब्रेकडाउन, volume के साथ",LL,-1))
    if l[i]<LL and c[i]>LL and pos>.6 and c[i]>o[i]: S.append(("रिवर्सल: नकली ब्रेकडाउन",LL,1))
    if h[i]>HH and c[i]<HH and pos<.4 and c[i]<o[i]: S.append(("रिवर्सल: नकली ब्रेकआउट",HH,-1))
    if f["rsi2"][i-1]<10 and c[i]>f["e200"][i] and c[i]>h[i-1]: S.append(("रिवर्सल: ज़्यादा बिका, ट्रेंड ऊपर",h[i-1],1))
    if f["rsi2"][i-1]>90 and c[i]<f["e200"][i] and c[i]<l[i-1]: S.append(("रिवर्सल: ज़्यादा चढ़ा, ट्रेंड नीचे",l[i-1],-1))
    for k in range(2,11):
        L=f["HH"][i-k]
        if c[i-k]>L and np.min(c[i-k:i])>L-.3*a and abs(l[i]-L)<.4*a and c[i]>L and c[i]>o[i] and pos>.55: S.append(("रीटेस्ट, ऊपर",L,1)); break
    for k in range(2,11):
        L=f["LL"][i-k]
        if c[i-k]<L and np.max(c[i-k:i])<L+.3*a and abs(h[i]-L)<.4*a and c[i]<L and c[i]<o[i] and pos<.45: S.append(("रीटेस्ट, नीचे",L,-1)); break
    return S
SL=.015
def build(C,S,di,lot):
    best=None; fee=94.4; Ks=sorted(K for K,cp in C if cp==di and abs(K/S-1)<.08 and C[K,cp][1]>=20)
    for K in Ks:
        for K2 in Ks:
            w=(K2-K)*di
            if not .003*S<=w<=.06*S: continue
            a,b=C[K,di][0],C[K2,di][0]; net=a*(1+SL)-b*(1-SL); ml=net*lot+fee; mg=(w-net)*lot-fee
            if net>0 and mg>=2*ml:
                q=(round(abs(K-S)/S,3),-mg/ml,K,K2,net,ml,mg,(2*SL*(a+b)*lot+fee)/ml)
                if best is None or q[:2]<best[:2]: best=q
    return best
def itm(C,S,di,lot):
    """Bought pair with the long leg inside the money: about 1:1, wins more often."""
    best=None; fee=94.4; Ks=sorted(K for K,cp in C if cp==di and abs(K/S-1)<.08 and C[K,cp][1]>=20)
    for K in Ks:
        for K2 in Ks:
            w=(K2-K)*di
            if not .015*S<=w<=.05*S: continue
            a,b=C[K,di][0],C[K2,di][0]; net=a*(1+SL)-b*(1-SL); ml=net*lot+fee; mg=(w-net)*lot-fee; o=(S-K)*di/S
            if net>0 and mg>0 and .01<=o<=.04 and .7<=mg/ml<=1.3:
                q=(abs(mg/ml-1),w,K,K2,net,ml,mg,(2*SL*(a+b)*lot+fee)/ml)
                if best is None or q[:2]<best[:2]: best=q
    return best
def sell(C,S,di,lot,kind):
    """Hedged selling. rise expected -> sell PUT below, buy a lower PUT; fall expected -> sell CALL above, buy a higher CALL. kind = target distance of the sold strike."""
    cp=-di; fee=94.4; Ks=sorted(K for K,c in C if c==cp and abs(K/S-1)<.14 and C[K,c][1]>=20); best=None
    for K in Ks:
        o=(S-K)*di/S
        if o<-.004: continue
        for K2 in Ks:
            w=(K-K2)*di
            if not .008*S<=w<=.05*S: continue
            a,b=C[K,cp][0],C[K2,cp][0]; cr=a*(1-SL)-b*(1+SL); mg=cr*lot-fee; ml=(w-cr)*lot+fee
            if cr<=0 or mg<=0 or ml<=0 or mg/ml<(.2 if kind>.02 else .4): continue
            q=(round(abs(o-kind),3),abs(w/S-.02),K,K2,cr,ml,mg,(2*SL*(a+b)*lot+fee)/ml)
            if best is None or q[:2]<best[:2]: best=q
    return best
R=[]
for t in range(1,T-1):
    d=DAY[t]
    for lag in (0,):
        Fo,Op=Z[t+lag]
        for s,f in F.items():
            i=f["ix"].get(d)
            if i is None or i<210 or s not in Op or s not in Fo: continue
            old={x for x,_,_ in state(f,i-1)}
            for st,lv,dd in state(f,i):
                if st in old: continue
                es=[e for e in Op[s] if (dt.date.fromisoformat(e)-dt.date.fromisoformat(DAY[t+lag])).days>=8]
                if not es: continue
                e=es[0]; C=Op[s][e]; S=Fo[s][0][4] or Fo[s][0][1]; lot=Fo[s][0][3]
                for di in (dd,):
                    for kind in ("buy","itm",0.,.02,.03,.05):
                        b=build(C,S,di,lot) if kind=="buy" else itm(C,S,di,lot) if kind=="itm" else sell(C,S,di,lot,kind)
                        if not b: continue
                        _,_,K,K2,net,ml,mg,cst=b; cp=di if kind in("buy","itm") else -di; path=[]
                        for j in range(t+lag+1,T):
                            left=(dt.date.fromisoformat(e)-dt.date.fromisoformat(DAY[j])).days
                            if left<0: break
                            x=Z[j][1].get(s,{}).get(e) or {}; a1,b1=x.get((K,cp)),x.get((K2,cp)); k=f["ix"].get(DAY[j])
                            if not a1 or not b1 or k is None: continue
                            v=(a1[0]*(1-SL)-b1[0]*(1+SL)-net) if kind in("buy","itm") else (net-a1[0]*(1+SL)+b1[0]*(1-SL)); g=(v*lot-94.4*.5)/ml; path.append((DAY[j],max(g,-1.05),(f["c"][k]-lv)*di/f["atr"][i],(f["c"][k]-f["e20"][k])*di/f["atr"][i],left))
                        if not path: continue
                        ni=N["ix"].get(d); r=dict(K=K,K2=K2,e=e,net=net,st=st,di=di,s=s,d=d,lag=lag,k=kind,ml=ml,rr=mg/ml,cst=cst,br=br[d],path=path,ext=(f["c"][i]-lv)*di/f["atr"][i],day=(f["c"][i]/f["c"][i-1]-1)*di*f["c"][i]/f["atr"][i],vr=float(f["vr"][i]),otm=(K-S)*di/S)
                        if ni: r.update(n20=(N["c"][ni]>N["e20"][ni]),n50=(N["e20"][ni]>N["e50"][ni]),nd=N["c"][ni]/N["c"][ni-1]-1)
                        R.append(r)
pickle.dump(R,open(h+'/R4.pkl','wb')); print(len(R),"trades")
