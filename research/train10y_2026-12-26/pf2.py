from pf import *
kq=lambda *a:np.isin(Q,[KY.index(k) for k in a]);st=STG[J];mom=np.asarray(X[K['ret120']])[I,J];at=np.asarray(X[K['atr']])[I,J]/C[I,J];calm=mom/at;to=np.asarray(X[K['to']])[I,J]
core=kq('MOM6','B250','B20','B55','VCP','NR7','RETEST','CB')&(st!=1)
t0=np.where(yr==2017)[0][0]
for a_,b_ in((2017,2026),(2017,2021),(2022,2026)):
    x=n[np.where(yr==a_)[0][0]-1];y=n[np.where(yr==b_)[0][-1]];Yn=(yr>=a_)&(yr<=b_);z=n[Yn];print('NIFTY',a_,b_,round(100*((y/x)**(248/Yn.sum())-1),1),'dd',round(100*(1-z/np.maximum.accumulate(z)).max(),1))
e=CB.index((3.,0,0,90));
for nm,kw in [('Rs 2000',dict(risk=2000.)),('Rs 5000',dict(risk=5000.)),('Rs 10000',dict(risk=10000.)),('0.5% compounding',dict(pct=.005)),('0.5% max 5% weight',dict(pct=.005,maxw=.05))]:
    for ex in[(3.,0,0,90),(3.,4.,0,90),(4.,6.,0,90),(5.,7.,0,200)]:
        for a_,b_ in((2017,2026),(2022,2026)):print(nm,ex,a_,b_,{k:(float(v) if not isinstance(v,dict) else {z:float(q) for z,q in v.items()}) for k,v in port(core,calm,CB.index(ex),start=a_,end=b_,**kw).items()})
