import sys,warnings,pickle,numpy as np;warnings.filterwarnings('ignore')
import hunt
from port import *
import collections
K=dict(ex=0,cut=.75,nf=0,itm=0);c=lambda n,G:G[:,J[n]]
volx=lambda G:c('volx',G)>=.84; dayp=lambda G:(c('dayp',G)>-.08)|(G[:,0]==3); dear=lambda G:c('strad',G)<.75
E=lambda G:volx(G)&dayp(G)&dear(G)
print('=== portfolio: one rule removed at a time')
T=book(E,**K);rep('BASE',T,1)
rep('no weak candle rule',book(lambda G:dayp(G)&dear(G),**K),1)
rep('no day direction rule',book(lambda G:volx(G)&dear(G),**K),1)
rep('no premium rule',book(lambda G:volx(G)&dayp(G),**K),1)
rep('premium <1.0',book(lambda G:volx(G)&dayp(G)&(c('strad',G)<1),**K),1)
rep('no max per day',book(E,99,**K),1)
rep('add yesterday range rule (far>1)',book(lambda G:E(G)&(c('far',G)>1),**K),1)
rep('nothing asked at all',book(lambda G:G[:,0]<9,99,**K),1)
print('=== trades a day per index')
for nm,mx in(('max4',4),('nolimit',99)):
    X_=book(E,mx,**K)
    for i,ix in enumerate(LOT):
        h=collections.Counter(x[0] for x in X_ if x[1]==i);n=len(D[ix]['day'])-15;q=collections.Counter(h.values());print(nm,ix,'days',n,'0:',n-len(h),dict(sorted(q.items())))
    if mx==99:
        # the fifth trade and later
        k=collections.Counter();L=[]
        for x in X_:
            k[x[0],x[1]]+=1
            if k[x[0],x[1]]>4:L.append(x)
        y=np.array([x[4] for x in L]);print('5th and later: n',len(y),'win',(y>0).mean(),'sum',y.sum(),'by year',{a:int(sum(x[4] for x in L if x[0][:4]==a)) for a in('2022','2023','2024','2025','2026')})
print('=== who stopped each signal (first reason), and what it would have made alone')
A=[]
for i,ix in enumerate(LOT):
    G=D[ix]['G'];Z=run(PP[ix],G,**K);ok=np.isfinite(Z[:,0]);day=D[ix]['day'];o=np.lexsort((np.array([1,0,2,3,4])[G[:,0].astype(int)],G[:,2],G[:,1]))
    last=-1
    for g in o:
        if not ok[g]:continue
        d=int(G[g,1])
        if d!=last:last=d;free=0;n=0
        r='weak' if not G[g,J['volx']]>=.84 else 'day' if not(G[g,J['dayp']]>-.08 or G[g,0]==3) else 'dear' if not G[g,J['strad']]<.75 else 'busy' if Z[g,2]<free else 'max4' if n>=4 else 'taken'
        if r=='taken':free=Z[g,3];n+=1
        A.append((r,Z[g,0],G[g,J['far']],day[d],i))
R=np.array([a[0] for a in A]);y=np.array([a[1] for a in A]);far=np.array([a[2] for a in A]);print('signals',len(y),'profitable',(y>0).sum(),'big >=5000',(y>=5000).sum())
for r in('weak','day','dear','busy','max4','taken'):q=R==r;print('%-6s n%6d  win%5d (%2.0f%%)  big%5d  sum%10.0f  avg%6.0f'%(r,q.sum(),(y[q]>0).sum(),100*(y[q]>0).mean(),(y[q]>=5000).sum(),y[q].sum(),y[q].mean()))
q=R=='taken';print('of taken, yesterday range rule would stop',(far[q]<=1).sum(),'of',q.sum(),'profitable',((far<=1)&q&(y>0)).sum(),'sum',y[q&(far<=1)].sum(),'| kept',y[q&(far>1)].sum())
print('=== after 2:40')
s=open('hunt.py').read();assert 'range(3,65)' in s;s=s.replace('range(3,65)','range(3,71)');M={};exec(compile(s.split("if __name__")[0],'h2','exec'),M)
L=[]
for i,ix in enumerate(LOT):
    G,_=M['signals'](PP[ix],D[ix]['TH']);q=(G[:,2]>64)&E(G);Z=run(PP[ix],G[q],**K);z=Z[np.isfinite(Z[:,0])];L.append(z[:,0])
y=np.concatenate(L);print('late signals',len(y),'win',(y>0).mean(),'sum',y.sum(),'avg',y.mean())
