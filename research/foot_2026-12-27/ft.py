import sys,pickle,time,numpy as np
sys.path[:0]=['/home/claude/cir'];import foot as F,school as S
R=pickle.load(open('y5.pkl','rb'));nf=S.nifty_moves(R.pop('NIFTY'));t=time.time();Z=[F.cases(v,nf) for v in R.values()];Z=np.concatenate(Z);print(Z.shape,round(time.time()-t,1),len(np.unique(Z[:,0])))
J=F.judge(Z,np.median(Z[:,0]))
for k,v in J['T'].items():print(k,[(x['n'],x['win'],x['avg'],x['t']) for x in v])
r=F.read([a for a in R['RELIANCE']]);print(r['W'],r['V'],r['lv'],r['st'])
