import numpy as np,json,itertools
from greek import FM,EX,T0
import bt
X=np.load('greek.npy');adr={}
for i,ix in enumerate(('NIFTY','SENSEX')):
    q=bt.load(ix);o,h,l,c=bt.bars(q['S']);dr=h.max(1)-l.min(1);adr[i]=[np.nan]*14+[dr[d-14:d].mean() for d in range(14,len(dr))]
LOT=(65,20);rich=np.array([x[11]/LOT[int(x[0])]/adr[int(x[0])][int(x[1])] for x in X]);old=X[:,10]<2025
# straddle premium in usual days for every row (the structure's own premium differs): taken from the straddle row of the same minute
key={(x[0],x[1],x[2]):r for x,r in zip(X,rich) if x[3]==0};rich=np.array([key.get((x[0],x[1],x[2]),np.nan) for x in X])
g=lambda y:dict(n=len(y),win=round(100*float((y>0).mean())),avg=round(float(y.mean())))
row=[]
for t,f,xp in itertools.product(T0,range(4),(0,1)):
    B=(X[:,2]==t)&(X[:,3]==f)&(X[:,9]==xp)&np.isfinite(rich)
    if f>1:B&=X[:,12]<=5000
    if (B&old).sum()<40:continue
    Q=np.quantile(rich[B&old],[.2,.35,.65,.8])
    for n1,k1 in [('any',B)]+[('cheap',B&(rich<q)) for q in Q[:2]]+[('dear',B&(rich>q)) for q in Q[2:]]:
        lim=None if n1=='any' else (rich[k1].max() if n1=='cheap' else rich[k1].min())
        for n2,k2 in (('any',k1),('tight',k1&(X[:,6]<.85)),('small',k1&(X[:,7]<.5)),('big',k1&(X[:,7]>.8))):
            a,b=X[k2&old],X[k2&~old]
            if len(a)<40 or len(b)<20:continue
            for e in range(5):
                if f<2 and e in(0,2):continue          # a bought pair needs a stop
                y,u=a[:,13+e],b[:,13+e];m=[y[a[:,0]==i].mean() if (a[:,0]==i).sum()>5 else -1 for i in(0,1)];row.append((y.mean()/y.std()*len(y)**.5 if min(m)>0 else -9,FM[f],t,xp,n1,lim,n2,EX[e],g(y),g(u)))
print(len(row));out={}
for nm,c in dict(gamma=lambda r:r[1] in FM[:2] and r[3]==1,vega_buy=lambda r:r[1] in FM[:2] and r[3]==0 and r[4]=='cheap',vega_sell=lambda r:r[1] in FM[2:] and r[3]==0 and r[4]=='dear',theta_side=lambda r:r[1] in FM[2:] and r[3]==1 and r[6] in('tight','small'),alpha=lambda r:r[1] in FM[:2] and r[3]==0 and r[6]=='tight').items():
    G=[r for r in row if c(r)];H=[r for r in G if r[0]>-9];r=max(G,key=lambda r:(r[0],r[8]['avg']));print(nm,'tried',len(G),'ok before',len(H),'ok both',sum(x[9]['avg']>0 for x in H));print('   ',r);out[nm]=dict(form=r[1],t=r[2],exp=r[3],prem=r[4],lim=r[5] and round(float(r[5]),3),mk=r[6],ex=r[7],a=r[8],b=r[9],tried=len(G),ok=len(H),both=sum(x[9]['avg']>0 for x in H))
json.dump(out,open('gk2.json','w'))
