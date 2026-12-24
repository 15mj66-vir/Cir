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
import multiprocessing as mp
def pair(C,S,di,lot,rmin):
    best=None; Ks=sorted(K for K,cp in C if cp==di and abs(K/S-1)<.10 and C[K,cp][1]>=20)
    for K in Ks:
        a=C[K,di][0]*(1+SL)
        for K2 in Ks:
            w=(K2-K)*di
            if not .003*S<=w<=.08*S: continue
            net=a-C[K2,di][0]*(1-SL); ml=net*lot+94.4; mg=(w-net)*lot-94.4
            if net>0 and mg>=rmin*ml:
                q=(round(abs(K-S)/S,3),-mg/ml,K,K2,net,ml,mg)
                if best is None or q[:2]<best[:2]: best=q
    return best
FE=["br","n20","n50","nd","dist20","dist50","dist200","e2050","rsi","rsi2","mom","vr","pos","atrp","hh","ll","ret1","ret5","ret20","sq","vol3","iv","skewoi","dte","rr","cost","di"]
def one(t):
    d=DAY[t]; Fo,Op=Z[t]; out=[]; ni=N["ix"].get(d)
    if not ni: return out
    nf=(br[d],N["c"][ni]/N["e20"][ni]-1,N["e20"][ni]/N["e50"][ni]-1,N["c"][ni]/N["c"][ni-1]-1)
    for s,f in F.items():
        i=f["ix"].get(d)
        if i is None or i<210 or s not in Op or s not in Fo: continue
        es=[e for e in Op[s] if (dt.date.fromisoformat(e)-dt.date.fromisoformat(d)).days>=8]
        if not es: continue
        e=es[0]; C=Op[s][e]; S=Fo[s][0][4] or Fo[s][0][1]; lot=Fo[s][0][3]; c,h,l,a=f["c"],f["h"],f["l"],f["atr"][i]; dte=(dt.date.fromisoformat(e)-dt.date.fromisoformat(d)).days
        atm=min((K for K,_ in C),key=lambda K:abs(K-S),default=None)
        if atm is None: continue
        iv=sum(C[atm,x][0] for x in(1,-1) if (atm,x) in C)/S/(dte/365)**.5; oc=sum(v[2] for (K,x),v in C.items() if x==1); op=sum(v[2] for (K,x),v in C.items() if x==-1)
        def feat(di,r,cost): return [nf[0],nf[1]*di,nf[2]*di,nf[3]*di,(c[i]-f["e20"][i])/a*di,(c[i]-f["e50"][i])/a*di,(c[i]-f["e200"][i])/a*di,(f["e20"][i]-f["e50"][i])/a*di,(f["rsi"][i]-50)*di,(f["rsi2"][i]-50)*di,float(np.nan_to_num(f["mom"][i]))*di,f["vr"][i],((c[i]-l[i])/max(h[i]-l[i],1e-9)-.5)*di,a/c[i],(c[i]-f["HH"][i])/a*di,(c[i]-f["LL"][i])/a*di,(c[i]/c[i-1]-1)*di,(c[i]/c[i-5]-1)*di,(c[i]/c[i-20]-1)*di,f["sq"][i],float(np.mean(f["vr"][i-3:i])),iv,(op/(oc+1) if di>0 else oc/(op+1)),dte,r,cost,di]
        def legs(L,ml,r,cost,di,kind,net):          # L [(qty,cp,K)] net: money received per unit
            res=None; top=-1
            for j in range(t+1,T):
                left=(dt.date.fromisoformat(e)-dt.date.fromisoformat(DAY[j])).days
                if left<0: break
                x=Z[j][1].get(s,{}).get(e) or {}; v=0
                for q,cp,K in L:
                    y=x.get((K,cp))
                    if not y: v=None; break
                    v+=q*y[0]*((1-SL) if q>0 else (1+SL))
                if v is None: continue
                g=max(((net+v)*lot-23.6*len(L))/ml,-1.05); top=max(top,g)
                if left<=1 or g>=.85*r: res=g; break
            if res is not None: out.append((t,s,kind,res,top,ml,feat(di,r,cost)))
        def spread(cp,dist,wid=.02):
            sg=1 if cp>0 else -1; Ks=[K for K,x in C if x==cp and C[K,x][1]>=20 and (K/S-1)*sg>.003]
            if len(Ks)<2: return None
            K=min(Ks,key=lambda K:abs((K/S-1)*sg-dist))
            if abs((K/S-1)*sg-dist)>.012: return None
            W=[k for k in Ks if .008*S<=(k-K)*sg<=.05*S]
            if not W: return None
            K2=min(W,key=lambda k:abs((k-K)*sg/S-wid)); A,B=C[K,cp][0],C[K2,cp][0]; cr=A*(1-SL)-B*(1+SL); return K,K2,cr,abs(K2-K),A+B
        if not (N["c"][ni]>N["e20"][ni]>N["e50"][ni]): continue
        for dist in (.02,.03,.04):
            for wid in (.004,.008,.012):
                pq=[]
                for cp in (1,-1):
                    sg=cp; Ks=[K for K,x in C if x==cp and C[K,x][1]>=20 and (K/S-1)*sg>.003]
                    if len(Ks)<2: break
                    K=min(Ks,key=lambda K:abs((K/S-1)*sg-dist))
                    if abs((K/S-1)*sg-dist)>.008: break
                    W=[k for k in Ks if (k-K)*sg>0]
                    if not W: break
                    K2=min(W,key=lambda k:abs((k-K)*sg/S-wid)); A,B=C[K,cp][0],C[K2,cp][0]; pq.append((K,K2,A*(1-SL)-B*(1+SL),abs(K2-K),A+B))
                if len(pq)<2: continue
                p,q=pq; cr=p[2]+q[2]; w=max(p[3],q[3]); mg=cr*lot-188.8; ml=(w-cr)*lot+188.8; co=(2*SL*(p[4]+q[4])*lot+188.8)/max(ml,1)
                if cr>0 and 300<ml<=3000 and mg>=.3*ml and co<=.6: legs([(-1,1,p[0]),(1,1,p[1]),(-1,-1,q[0]),(1,-1,q[1])],ml,mg/ml,co,1,f"c{dist}_{wid}",cr)
    return out
if __name__=="__main__":
    import gc; gc.freeze(); R=[]
    for t in range(1,T-1):
        R+=one(t)
        if t%50==0: print(t,len(R),flush=True)
    pickle.dump((DAY,FE,R),open(h+"/R12.pkl","wb")); print(len(R),"trades")
