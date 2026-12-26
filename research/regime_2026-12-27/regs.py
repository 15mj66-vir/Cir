"""Records of the seven regime tools, written into the app."""
import json
from an import *
def s(r):return dict(n=len(r),win=int(round(100*(r>0).mean())),avg=round(float(r.mean()),3),pf=round(float(r[r>0].sum()/max(-r[r<0].sum(),1e-9)),2)) if len(r)>=20 else None
out=dict(years=['2018–22','2023–26'],b=D[-1])
for nm,f in(('move',lambda k:k not in fit2.OFF),('dip',lambda k:k in fit2.DIP)):
    A,MA,VM,V,R,T,E=fit2.prep(f);tr=T<cut;X=[O[x[1],x[2]] for x in A];yes=base(A,VM,V) if nm=='move' else V[:,fit2.AG.index('wk')]>0;gr=np.array([G.grade(x) for x in X]);st_=np.array([x['st'] for x in X]);vs=np.array([x['vs'] for x in X]);Y=np.array([D[t][:4] for t in T])
    out[nm]=dict(cell={f'{a}|{b}':[s(R[tr&(st_==a)&(vs==b)]),s(R[~tr&(st_==a)&(vs==b)])] for a in(1,0,-1) for b in(0,1,2)},grade={g:[s(R[tr&yes&(gr==g)]),s(R[~tr&yes&(gr==g)])] for g in 'ABC'},before=[s(R[tr&yes]),s(R[~tr&yes])],after=[s(R[tr&yes&(gr!='C')]),s(R[~tr&yes&(gr!='C')])],by={y:[s(R[(Y==y)&yes&(gr!='C')]),s(R[(Y==y)&yes])] for y in sorted(set(Y))})
json.dump(out,open('/home/claude/cir/regime.json','w'),ensure_ascii=False,indent=0);print(json.dumps({k:{a:b for a,b in out[k].items() if a!='cell'} for k in('move','dip')},ensure_ascii=False))
