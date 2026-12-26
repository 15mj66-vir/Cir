from pf import *
kq=lambda *a:np.isin(Q,[KY.index(k) for k in a]);st=STG[J];mom=np.asarray(X[K['ret120']])[I,J];at=np.asarray(X[K['atr']])[I,J]/C[I,J];calm=mom/at
core=kq('MOM6','B250','B20','B55','VCP','NR7','RETEST','CB')&(st!=1);rd=(Q==KY.index('RAND'))
for ex in[(3.,0,0,90),(3.,4.,0,90),(3.,5.,0,90),(4.,5.,0,90),(4.,6.,0,90),(4.,7.,0,200),(5.,7.,0,200)]:
    e=CB.index(ex);a=port(core,calm,e,start=2017);b=[port(rd&(st!=1),np.random.default_rng(s).random(len(I)),e,start=2017) for s in range(6)];c=[port(core,np.random.default_rng(s).random(len(I)),e,start=2017) for s in range(4)]
    print(ex,'ranked',a['net']//1000,a['pf'],a['win'],a['dd'],a['n'],'| random share',[x['net']//1000 for x in b],np.mean([x['pf'] for x in b]).round(2),'| setup, random pick',[x['net']//1000 for x in c],np.mean([x['pf'] for x in c]).round(2),flush=True)
