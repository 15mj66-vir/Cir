"""Weak rise or wild market against all other days, for purchases the app says yes to: gap with a 90% range from resampling whole days, and by year. Adds it to envir.json."""
import json,numpy as np
D=list(np.load('panel.npz')['d'].astype(str));cut=next(i for i,d in enumerate(D) if d>='2023-01-01');P='/home/claude/cir/envir.json';J=json.load(open(P));J['gate']={}
for nm in('move','dip'):
    z=np.load(f'g_{nm}.npz');ok=z['ok'];R,T,E=z['R'][ok],z['T'][ok],z['E'][ok];b=np.isin(E,['WB','HV']);rng=np.random.default_rng(1);o=[]
    for q in(T<cut,T>=cut):
        u,i=np.unique(T[q],return_inverse=True);r,w=R[q],b[q];f=lambda m:np.bincount(i,m,len(u));a=[f(r*~w),f(~w*1.),f(r*w),f(w*1.)];k=rng.integers(0,len(u),(4000,len(u)));s=[x[k].sum(1) for x in a];g=s[0]/s[1]-s[2]/s[3];o.append(dict(bad=dict(n=int(w.sum()),avg=round(float(r[w].mean()),3),win=round(100*float((r[w]>0).mean()))),rest=dict(n=int((~w).sum()),avg=round(float(r[~w].mean()),3),win=round(100*float((r[~w]>0).mean()))),gap=round(float(r[~w].mean()-r[w].mean()),3),lo=round(float(np.percentile(g,5)),3),hi=round(float(np.percentile(g,95)),3)))
    Y=np.array([D[t][:4] for t in T]);yr={y:[round(float(R[(Y==y)&~b].mean()),2),round(float(R[(Y==y)&b].mean()),2),int(((Y==y)&b).sum())] for y in sorted(set(Y)) if ((Y==y)&b).sum()>=20};J['gate'][nm]=dict(ab=o,years=yr);print(nm,o,yr)
json.dump(J,open(P,'w'),ensure_ascii=False,indent=0)
