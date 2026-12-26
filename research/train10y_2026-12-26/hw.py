from pf import *
import sim
kq=lambda *a:np.isin(Q,[KY.index(k) for k in a]);st=STG[J];mom=np.asarray(X[K['ret120']])[I,J];at=np.asarray(X[K['atr']])[I,J]/C[I,J];calm=mom/at
core=(D>0)&kq('MOM6','B250','B20','B55','VCP','NR7','RETEST','CB','RAND')
m=np.where(core)[0];G=[(s,0,tg,hd) for s in(2.,3.,4.,5.,6.) for tg in(.5,.75,1.,1.5) for hd in(20,40,90)]
r,xd=sim.sim(I[m],J[m],D[m],O,H,L,C,np.asarray(X[0]).astype(float),np.array(G,float),np.full(len(m),.0045));y=yr[J[m]];s=STG[J[m]];q=Q[m]
for e,g in enumerate(G):
    v=r[:,e];ok_=~np.isnan(v)&(s!=1);c=ok_&(q!=KY.index('RAND'));k=ok_&(q==KY.index('RAND'));a=v[c&(y<=2021)];b=v[c&(y>2021)]
    if (b>0).mean()>.5:print(g,f"train {a.mean():+.3f} test {b.mean():+.3f} win {100*(b>0).mean():.0f} pf {b[b>0].sum()/-b[b<0].sum():.2f} random test {v[k&(y>2021)].mean():+.3f}")
