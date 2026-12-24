import pickle,numpy as np,json,collections
DAY,R=pickle.load(open('R10.pkl','rb')); P=("2024-07","2025-05","2026-01","2027"); K=collections.defaultdict(list)
KEY=lambda di,f:("cb" if di>0 else "pb")+"n" if f.startswith("buyN") else ("ps" if di>0 else "cs")+"n" if f.startswith("sellN") and f.endswith("b") else ("fb" if di>0 else "fs")+("h" if "H" in f else "n") if f.startswith("fut") else None
for r in R:
    k=KEY(r[4],r[5]); cap=5000 if k in("csn","psn") else 1e9 if k in("fbn","fsn") else 1e4
    if k and r[7]<=cap:
        for lab,ok in (("",1),("N",r[9]),("S",r[10]>.5)):
            if ok: K[k,r[3],r[5],lab].append((DAY[r[0]],r[6]/r[7]))
r4=pickle.load(open('R4.pkl','rb')); print(r4[0].keys(),collections.Counter((r['k'],r['di']) for r in r4))
for r in r4:
    if r['ml']>1e4: continue
    k=("cb" if r['di']>0 else "pb")+"h" if r['k'] in("buy","itm") else ("ps" if r['di']>0 else "cs")+"h"; g=r.get('R',r.get('x',r['path'][-1][1] if r.get('path') else None))
    for lab,ok in (("",1),("S",r['br']>.5)):
        if ok and g is not None: K[k,r['st'],str(r['k']),lab].append((r['d'],g))
O={}
for q,v in K.items():
    if len(v)<60: continue
    d=np.array([a for a,_ in v]); x=np.array([b for _,b in v]); z=[x[(d>=a)&(d<b)] for a,b in zip(P,P[1:])]; ok=all(len(y)>=12 and y.mean()>0 for y in z) and (x>0).mean()>.5; O.setdefault(q[0],[]).append((ok,x.mean(),dict(st=q[1],f=q[2],c=q[3],n=len(x),win=round(100*float((x>0).mean())),avg=round(float(x.mean()),3),pf=round(float(x[x>0].sum()/-x[x<=0].sum()),2),ok=bool(ok))))
B={k:max(v,key=lambda a:(a[0],a[1]))[2] for k,v in O.items()}
for k in sorted(B): print(k,B[k])
json.dump(B,open('kinds.json','w'),ensure_ascii=False)
