import pickle,numpy as np,collections
exec(open('fut9.py').read().split("T=[]")[0].split("ab=collections")[0])
c,a,b=N["c"],N["e20"],N["e50"]; REG={}
for i,d in enumerate(N["d"]): REG[d]="UP" if c[i]>a[i]>b[i] else "DOWN" if c[i]<a[i]<b[i] else "SIDE"
print(collections.Counter(v for d,v in REG.items() if d>="2024-07"))
P=("2024-07","2025-05","2026-01","2027"); K=collections.defaultdict(list)
DAY,R=pickle.load(open('R10.pkl','rb'))
for r in R:
    if "N" in r[5] : continue
    if r[7]<=1e4 or r[5].startswith("fut") and "H" not in r[5]: K[REG.get(DAY[r[0]]),r[3],r[4],r[5]].append((DAY[r[0]],r[6]/r[7],r[7]))
for r in pickle.load(open('R11.pkl','rb'))[1]:
    if r[6]>=2000: K[REG.get(DAY[r[0]]),r[3],r[4],f"pair{r[5]}cap{r[6]}c{r[7]}"].append((DAY[r[0]],r[8]/r[9],r[9]))
import sys; sys.path.insert(0,'/home/claude/cir'); 
for r in pickle.load(open('R4.pkl','rb')):
    if r['ml']>1e4: continue
    g=0; top=0
    for p in r['path']:
        g=p[1]; top=max(top,g)
        if p[4]<=1 or g>=.85*r['rr'] or p[2]<-1 or r['rr']>=1.5 and top>.6 and g<.6*top: break
    K[REG.get(r['d']),r['st'],r['di'],f"H-{r['k']}"].append((r['d'],g,r['ml']))
z7=np.load('R7.npz'); 
for k in np.unique(z7["k"]):
    for di in (1,-1):
        m=(z7["k"]==k)&(z7["X"][:,-1]==di)&((k=="fut")|(z7["ml"]<=1e4))
        if m.sum():
            for y,x,q in zip(z7["Y"][m],z7["x"][m],z7["ml"][m]): K[REG.get(str(y)),"(हर दिन)",di,str(k)].append((str(y),min(x,10),q))
O=[]
for q,v in K.items():
    if len(v)<80 or q[0] is None: continue
    d=np.array([a[0] for a in v]); x=np.array([a[1] for a in v]); D=collections.defaultdict(list); [D[a].append(b) for a,b in zip(d,x)]; m=np.array([np.mean(u) for u in D.values()]); t=m.mean()/m.std()*len(m)**.5; z=[x[(d>=a)&(d<b)] for a,b in zip(P,P[1:])]; O.append((all(len(y)>=12 and y.mean()>0 for y in z),t,q,len(v),len(m),100*(x>0).mean(),x.mean(),x[x>0].sum()/max(1e-9,-x[x<=0].sum()),[y.mean() if len(y) else 0 for y in z]))
print(len(O),"tested")
for reg in ("UP","DOWN","SIDE"):
    L=[o for o in O if o[2][0]==reg]; G=[o for o in L if o[0] and o[5]>50]; print(f"\n== {reg}: {len(G)} of {len(L)} pass (3 periods, win>50)")
    for o in sorted(G,key=lambda o:-o[1])[:12]: print(f"  {o[2][1][:32]:32} {o[2][2]:+d} {o[2][3]:16} n{o[3]:5} days{o[4]:4} win{o[5]:3.0f} avg{o[6]:+.3f} pf{o[7]:.2f} t{o[1]:.1f} |"," ".join(f"{y:+.2f}" for y in o[8]))
