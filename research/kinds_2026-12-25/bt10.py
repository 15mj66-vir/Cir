"""Every kind of trade on every setup, both directions, on NSE's own closing prices. One row per finished trade."""
import re,pickle,numpy as np,collections,glob,os,datetime as dt
exec(open('fut9.py').read().split("T=[]")[0]); del raw
P_=sorted(glob.glob('raw/*.pkl')); DAY=[os.path.basename(p)[:10] for p in P_]; T=len(DAY); Z=[pickle.load(open(p,'rb')) for p in P_]; SL=.015; import gc; gc.freeze()
ORD=[dt.date.fromisoformat(d).toordinal() for d in DAY]; E=lambda e:dt.date.fromisoformat(e).toordinal(); R=[]
for s,f in F.items():
    for t in range(1,T-1):
        i=f["ix"].get(DAY[t]) if "ix" in f else None
        if "ix" not in f: f["ix"]={d:k for k,d in enumerate(f["d"])}; i=f["ix"].get(DAY[t])
        if i is None or i<210: continue
        S_=state(f,i)
        if not S_: continue
        Fo,Op=Z[t]
        if s not in Op or s not in Fo: continue
        es=[e for e in Op[s] if E(e)-ORD[t]>=8]
        if not es: continue
        e=es[0]; C=Op[s][e]; S=Fo[s][0][4] or Fo[s][0][1]; lot=Fo[s][0][3]; fu={x[0]:x[1] for x in Fo[s]}; at=f["atr"][i]/f["c"][i]*S
        def path(legs,fut=0):
            """Day by day closing value of the legs [(qty,cp,K)] and one future, after the spread on the way out."""
            for j in range(t+1,T):
                left=E(e)-ORD[j]
                if left<0: return
                x=Z[j][1].get(s,{}).get(e) or {}; v=0
                for q,cp,K in legs:
                    y=x.get((K,cp))
                    if not y: v=None; break
                    v+=q*y[0]*((1-SL) if q>0 else (1+SL))
                if v is None: continue
                if fut:
                    y=[z for z in Z[j][0].get(s,()) if z[0]==e]
                    if not y: continue
                    v+=fut*y[0][1]*(1-fut*.0005)
                yield j,left,v
        def near(cp,x,mv=10):
            K=[K for K,c in C if c==cp and C[K,c][1]>=mv]
            if not K: return None
            K=min(K,key=lambda K:abs(K/S-1-x)); return K if abs(K/S-1-x)<.012 else None
        for nm,L,di in S_:
            L=L/f["c"][i]*S; brk=lambda j:(lambda k:k is not None and (f["c"][k]/f["c"][i]*S-L)*di<-at)(f["ix"].get(DAY[j]))
            def add(form,legs,net,risk,mar,stop,tg,fut=0,trail=0,br=True,fee=0):
                g=None; top=0
                for j,left,v in path(legs,fut):
                    g=(net+v)*lot-fee; top=max(top,g)
                    if left<=1 or stop and g<=-stop or tg and g>=tg or br and brk(j) or trail and top>.6*trail and g<.6*top: break
                if g is not None: R.append((t,j,s,nm,di,form,g,risk,mar,NU.get(DAY[t])==(di>0),BR[DAY[t]],top/risk))
            cp=di; K=near(cp,0)          # bought option, nothing against it
            if K is not None:
                p=C[K,cp][0]*(1+SL); q=p*lot
                if q>=1500:
                    add("buyN",[(1,cp,K)],-p,q,q,0,0,trail=q,fee=47); add("buyN50",[(1,cp,K)],-p,q/2,q,q/2,0,trail=q/2,fee=47); add("buyN1",[(1,cp,K)],-p,q/2,q,q/2,q/2,fee=47)
            for x in (.03,.06):          # sold option, nothing against it
                K=near(-di,-di*x,20)
                if K is None: continue
                p=C[K,-di][0]*(1-SL); q=p*lot
                if q<1500: continue
                add(f"sellN{int(x*100)}",[(-1,-di,K)],p,q,.18*S*lot,q,.85*q,br=False,fee=47); add(f"sellN{int(x*100)}b",[(-1,-di,K)],p,q,.18*S*lot,q,.85*q,fee=47)
            if e in fu:
                u=fu[e]; pr=max((S-L)*di+at,.5*at)
                if pr<3*at:
                    fee=.0009*u*lot+47
                    for tg in (.5,1,2): add(f"fut{tg}",[],-di*u*(1+di*.0005),pr*lot,.18*S*lot,pr*lot,tg*pr*lot,fut=di,fee=fee)
                for x in (0,.03):       # the future with a bought option that caps its loss
                    K=near(-di,-di*x)
                    if K is None: continue
                    p=C[K,-di][0]*(1+SL); ml=((u-K)*di+p)*lot+fee if pr<3*at else 0
                    if ml>1500:
                        for tg in (.5,1,2): add(f"futH{int(x*100)}_{tg}",[(1,-di,K)],-di*u*(1+di*.0005)-p,ml,.06*S*lot,0,tg*ml,fut=di,fee=fee+47)
pickle.dump((DAY,R),open('R10.pkl','wb')); print(len(R))
