import sys,time,json,pickle,numpy as np
sys.path[:0]=['../..','.']; import quant as Q,rank,methods as G
z=np.load("panel.npz")
class H: pass
H=H();H.names=list(map(str,z['n']));H.days=list(z['d']);H.X=z['x'];n=len(H.days);t0=time.time()
C,T,U,B,RS=rank.cross(H);kk=U.any(1);H.names=[a for a,b in zip(H.names,kk) if b];H.X=H.X[:,kk];C,U,RS=C[kk],U[kk],RS[kk];X=H.X;del T;print(len(C))
U[:,:260]=False;print('U/day',U[:,300:].sum(0).mean(),time.time()-t0,flush=True)
F={};pos={};S={};EX=Q.EXIT['EQ'];tc={}
def trade(j,t):
    """entry at next open after day t; returns R, exit day"""
    if (j,t) in tc: return tc[j,t]
    r=None
    if j in F:
        f=F[j];i=pos[j].get(t)
        if i is not None and i>=252 and i+1<len(f['c']):
            e=f['o'][i+1]*1.001;st=float(Q.first_stop(f,i,e));top=f['hh250'][i]
            if not(st>=f['o'][i+1] or abs(f['o'][i+1]-f['c'][i])>f['atr'][i] or top>e and (top-e)/(e-st)<1):
                x,px,w,_=Q.walk(1,f['o'],f['h'],f['l'],f['c'],f['atr'],f['e20'],f['ll10'],i+1,e,st,.001,EX['trail'],EX['be'],EX['slow'],EX['hold']);r=((px*.9987-e*1.0013)/(e-st),int(f['ix'][x]))
    tc[j,t]=r;return r
def add(k,j,t,sc): S.setdefault(k,{}).setdefault(t,[]).append((float(sc),j))
rows=[]
for j in np.where(U.any(1))[0]:
    x=X[:,j];ix=np.where(~np.isnan(x[3]))[0]
    if len(ix)<300: continue
    o,h,l,c,v=[x[q,ix].astype(float) for q in range(5)];h=np.maximum(h,np.maximum(o,c));l=np.minimum(l,np.minimum(o,c));f=Q.features(o,h,l,c,v);f['ix']=ix;F[j]=f;pos[j]={int(t):i for i,t in enumerate(ix)};rs=np.nan_to_num(RS[j,ix],nan=.5)
    for k,y in (('ichi',G.ichimoku(f)),('smc',G.structure(f)),('vote',G.vote(f)),('calm',G.calm(f))):
        for i in np.where(y)[0]:
            if U[j,ix[i]]: add(k,j,int(ix[i]),rs[i])
    m,_,_=G.debate(f,rs)
    for i in np.where(m>0)[0]:
        if U[j,ix[i]]: add('debate',j,int(ix[i]),m[i]+rs[i])
    for k,y in Q.signals(f).items():
        for i in np.where(y)[0]:
            if U[j,ix[i]]: add('b_'+k,j,int(ix[i]),rs[i])
print('signals',time.time()-t0,flush=True)
D=range(300,n-1)
last=[t for t in D if H.days[t][5:7]!=H.days[t+1][5:7]]
for t,s in G.multifactor(X,C,U,last).items():
    for j in np.argsort(-s)[:3]: add('mfac',j,t,s[j])
f=lambda a,b:None
RK=G.ranker(X,C,U,list(D));print('ranker',time.time()-t0,flush=True)
for t,s in RK.items():
    for j in np.argsort(-s)[:10]: add('qlib',j,t,s[j])
# picker: best base strategy by trades already closed
BR={k:sorted((r[1],r[0]) for t,L in S[k].items() for _,j in sorted(L,reverse=True)[:3] if (r:=trade(j,t))) for k in S if k.startswith('b_')}
import bisect
pick={}
for t in D:
    best=(0,None)
    for k,v in BR.items():
        i=bisect.bisect_left(v,(t,-1e9));y=[a[1] for a in v[max(0,i-40):i]]
        if len(y)>=20 and np.mean(y)>best[0]: best=(np.mean(y),k)
    if best[1]:
        pick[t]=best[1]
        for sc,j in S[best[1]].get(t,[]): add('pick',j,t,sc)
rng=np.random.default_rng(7)
for q in range(5):
    for t in D:
        for j in rng.choice(np.where(U[:,t])[0],3,replace=False): add(f'rand{q}',int(j),t,rng.random())
def book(k):
    held={};out=[]
    for t in D:
        held={j:x for j,x in held.items() if x>t};m=0
        for sc,j in sorted(S[k].get(t,[]),reverse=True):
            if m>=3 or len(held)>=10: break
            if j in held: continue
            r=trade(j,t)
            if r is None: continue
            held[j]=r[1];out.append((t,r[0],r[1]));m+=1
    return out
P=[('2017-20','2017','2021'),('2021-23','2021','2024'),('2024-26','2024','2027')];res={}
def st(v):
    v=np.array(v);return dict(n=len(v),win=round(100*float((v>0).mean())) if len(v) else 0,r=round(float(v.mean()),3) if len(v) else 0,pf=round(float(v[v>0].sum()/max(-v[v<0].sum(),1e-9)),2) if len(v) else 0)
pickle.dump((S,{k:v for k,v in tc.items()},B,H.days,H.names),open('sig.pkl','wb'))
for flt in (0,1):
  print('--- breadth filter',flt)
  for k in sorted(S):
    K=S[k];S[k]={t:v for t,v in K.items() if not flt or B[t]>.5};b=book(k);S[k]=K;y=[r for _,r,_ in b]
    if not y: continue
    r=dict(all=st(y),**{p:st([r for t,r,_ in b if a<=H.days[t]<z_]) for p,a,z_ in P});r['t']=round(float(np.mean(y)/(np.std(y)/len(y)**.5)),1);yr={}
    for t,q,_ in b: yr.setdefault(H.days[t][:4],[]).append(q)
    r['yr']=sum(np.sum(v)>0 for v in yr.values()),len(yr);res[k+('_b' if flt else '')]=r
    print(f"{k:12s} n{r['all']['n']:5d} win{r['all']['win']:3d} R{r['all']['r']:+.3f} PF{r['all']['pf']:.2f} t{r['t']:+.1f} | "+' '.join(f"{r[p]['r']:+.2f}/{r[p]['pf']:.2f}/{r[p]['n']}" for p,_,_ in P)+f" yrs {r['yr']}",flush=True)
json.dump(res,open('res.json','w'),default=float)
