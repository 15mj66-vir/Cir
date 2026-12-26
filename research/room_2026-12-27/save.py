import json,sys,numpy as np
from fit import L,D,cut,AG,room
DIP=('meanrev','pullback');out={};U={(x[1],x[2]):x for x in L}
def s(r):r=np.array(r,float);return dict(n=len(r),win=int(round(100*(r>0).mean())),avg=round(float(r.mean()),3),pf=round(float(r[r>0].sum()/-r[r<0].sum()),2))
A=list({(x[1],x[2]):x for x in L if x[0] not in DIP+('supertrend','emacross','choch')}.values());V=np.array([[room.votes(x[5])[k] for k in AG] for x in A]);R=np.array([x[4]['trail'][0] for x in A]);T=np.array([x[2] for x in A]);E=np.array([x[4]['trail'][1] for x in A]);tr=T<cut;q=tr&(E<cut);X=np.concatenate([V==1,V==0,V==-1],1).astype(float);y=np.clip(R,-2,6);m=y[q].mean();W=np.linalg.solve(X[q].T@X[q]+300*np.eye(30),X[q].T@(y[q]-m));P=m+X@W
out['base']=round(float(m),4);out['w']={k:[round(float(W[i+10*j]),4) for j in (0,1,2)] for i,k in enumerate(AG)}
W2=np.array([out['w'][k][j] for j in range(3) for k in AG]);P=np.where((V>0).sum(1)>(V<0).sum(1),out['base']+X@W2,-1.)
out['move']=dict(learn=dict(yes=s(R[tr&(P>0)]),no=s(R[tr&(P<=0)])),judge=dict(yes=s(R[~tr&(P>0)]),no=s(R[~tr&(P<=0)])))
B=list({(x[1],x[2]):x for x in L if x[0] in DIP}.values());w=np.array([room.votes(x[5])['wk'] for x in B]);R=np.array([x[4]['trail'][0] for x in B]);t2=np.array([x[2]<cut for x in B]);out['dip']=dict(learn=dict(yes=s(R[t2&(w>0)]),no=s(R[t2&(w<=0)])),judge=dict(yes=s(R[~t2&(w>0)]),no=s(R[~t2&(w<=0)])));out['years']=['2018–22','2023–26'];out['b']=D[-1]
json.dump(out,open('/home/claude/15mj66-vir/cir/room.json','w'),ensure_ascii=False,indent=0);print(json.dumps(out,ensure_ascii=False))
import fit2
A,MA,VM,V,R,T,E=fit2.prep(lambda k:k not in fit2.OFF);tr=T<cut
Pc=out['base']+sum(np.array([out['w'][k][1-v] for v in V[:,i]]) for i,k in enumerate(AG));Pm=(VM>0).sum(1)-(VM<0).sum(1);n=((V>0).sum(1)+(VM>0).sum(1))>((V<0).sum(1)+(VM<0).sum(1));z=(Pc>0)&(Pm>0)&n
out['move']=dict(learn=dict(yes=s(R[tr&z]),no=s(R[tr&~z])),judge=dict(yes=s(R[~tr&z]),no=s(R[~tr&~z])));Y=np.array([D[t][:4] for t in T]);out['by']={u:[s(R[(Y==u)&z]),s(R[(Y==u)&~z])] for u in sorted(set(Y))}
json.dump(out,open('/home/claude/15mj66-vir/cir/room.json','w'),ensure_ascii=False,indent=0);print(json.dumps({k:out[k] for k in('move','by')},ensure_ascii=False))
