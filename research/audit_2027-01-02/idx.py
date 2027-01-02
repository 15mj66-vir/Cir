import warnings;warnings.filterwarnings('ignore')
import bt
from port import *
NM=bt.NAMES;SETS=[i for i,n in enumerate(NM) if (n.startswith('comp') and n.endswith('_t')) or n in('orb3','orb6','orb12','pd','pull','mom6a','mom6b','mom12','mom3','noise','bos','gapgo')]
R=[]
for ii,ix in enumerate(LOT):
    P=PP[ix];bt.TRAIN=(P['day']<'2025-01-01').mean();G,_,F=bt.signals(P['S'],np.ones_like(P['S']));G=G[np.isin(G[:,0],SETS)];d=G[:,1].astype(int);b=G[:,2].astype(int);s=G[:,3];k=d>=15;G,d,b,s=G[k],d[k],b[k],s[k];x=P['c'][d,b];far=(x-(P['PH']+P['PL'])[d]/2)*s/(P['PH']-P['PL'])[d];gap=(P['o'][d,0]-P['PC'][d])*s/P['adr'][d];pdv=(P['PC']-P['PC2'])[d]*s/P['adr'][d]
    at=np.round(x/P['step'])*P['step'];j=np.clip(np.round((at-P['K0'][d])/P['step']).astype(int),0,63);i=b*5+4;sd=(P['C'][d,0,j,i]+P['C'][d,1,j,i])/x*100;ds=G[:,4]/G[:,5];H=G[:,:6].copy();H[:,0]=G[:,0];Z=run(P,H,ex=0,risk=3000.,cut=.75,itm=2);R.append((P['day'],G,d,b,s,far,gap,pdv,sd,ds,Z))
def go(t,rng=1,call=1,pr=1,dst=1,mx=2):
    T=[]
    for ii,(day,G,d,b,s,far,gap,pdv,sd,ds,Z) in enumerate(R):
        m=np.isfinite(Z[:,0])
        if rng:m&=far>1
        if call:m&=(s<0)|((gap<.3)&(pdv<.6))
        if pr:m&=sd<1
        if dst:m&=ds>2
        last=-1
        for g in np.lexsort((G[:,0],b,d)):
            if not m[g]:continue
            if d[g]!=last:last=d[g];fr=0;n=0
            if Z[g,2]<fr or n>=mx:continue
            fr=Z[g,3];n+=1;T.append((day[d[g]],ii,0,s[g],*Z[g]))
    rep(t,T);y=np.array([q[4] for q in T]);dy=np.array([q[0] for q in T]).astype(str);print('     ',{k:int(y[np.char.startswith(dy,k)].sum()) for k in('2022','2023','2024','2025','2026')})
go('IDX50 now');go('no range rule',rng=0);go('no CALL-overrun rule',call=0);go('no premium rule',pr=0);go('no near-stop rule',dst=0);go('4 a day',mx=4);go('no cap',mx=99);go('nothing',0,0,0,0,99)
print('---- combos');go('no near-stop, 4 a day',dst=0,mx=4);go('no near-stop, no cap',dst=0,mx=99);go('no near-stop, 3 a day',dst=0,mx=3)
for ii,(day,G,d,b,s,far,gap,pdv,sd,ds,Z) in enumerate(R):
    for g in np.where(Z[:,0]<-9000)[0][:6]:
        P=PP[list(LOT)[ii]];x0=P['S'][d[g],b[g]*5+4];st=P['step'];K=round(x0/st)*st-s[g]*2*st;jj=int(round((K-P['K0'][d[g]])/st));cp=0 if s[g]>0 else 1;m0,z=int(Z[g,2]),int(Z[g,3]);print(day[d[g]],list(LOT)[ii],NM[int(G[g,0])],'s',s[g],'m',m0,z,'pnl',Z[g,0],'K',K,'S',P['S'][d[g],[m0-1,z-2,z-1,z]],'C',P['C'][d[g],cp,jj,m0-1:z+2][-8:],'O',P['O'][d[g],cp,jj,m0:z+2][-8:],'lots',Z[g,7])
