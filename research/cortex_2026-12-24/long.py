import sys,json,time,numpy as np
sys.path.insert(0,'/home/claude/cir'); import evolve as V
R=json.load(open('wf0.json'))+json.load(open('wf1.json')); a=np.concatenate([r['next'] for r in R]); m=np.concatenate([r['mom'] for r in R])
print('quarters',len(R),'passed',sum(r['ok'] for r in R),'| best formula next quarter: mean/10d %.4f t %.2f n %d'%(a.mean(),V.tstat(a),len(a)),'| plain momentum %.4f t %.2f'%(m.mean(),V.tstat(m)))
z=np.load('tac/panel.npz'); X=z['x']; d=z['d']; to=np.nan_to_num(X[5]).astype(float); cs=np.cumsum(np.insert(to,0,0,axis=1),1); T=np.zeros(to.shape); T[:,60:]=(cs[:,61:]-cs[:,1:-60])/60
U=(T>1e8)&~np.isnan(X[3])&(np.nan_to_num(X[3])>20); k=U.any(1); X=X[:,k]; U=U[k]; print(X.shape,flush=True); t=time.time()
r=V.lab(X,U,seed=1,nulls=12,pop=60,gens=6); r['sec']=time.time()-t; r['split']=str(d[130+int(((X.shape[2]-11-130)/10)*.6)*10]); print(json.dumps(r,ensure_ascii=False,default=str))
F,c=V.terms(X,U); Y=V.ahead(c,U); D=np.arange(130,X.shape[2]-11,10); q=int(len(D)*.6)
for n,T_ in [('found',r['T']),('r126','r126'),('smooth*r126',('mul','smooth','r126'))]:
    b=V.basket(V.ev(T_,F),Y,D); e=[str(d[x])[:4] for x in D[:len(b)]]; print(n,{y:round(float(np.mean([v for v,w in zip(b,e) if w==y]))*25.2*100,1) for y in sorted(set(e))})
json.dump(dict(quarters=R,long=r),open('evolve_res.json','w'),ensure_ascii=False,default=str)
