import warnings;warnings.filterwarnings('ignore')
import port as Q
from port import *
s=open('hunt.py').read().replace('range(3,65)','range(3,71)');M={'__name__':'h'};open('hunt71.py','w').write(s);import hunt71
K=dict(ex=0,cut=.75,nf=0,itm=0)
for i in D:G,_=hunt71.signals(PP[i],D[i]['TH']);D[i]['G']=G
E=lambda last,lo=0:(lambda G:(G[:,J['volx']]>=.84)&((G[:,J['dayp']]>-.08)|(G[:,0]==3))&(G[:,J['strad']]<.75)&(G[:,2]<=last)&(G[:,2]>=lo))
for l,t in((64,'2:40'),(65,'2:45'),(66,'2:50'),(67,'2:55'),(68,'3:00'),(69,'3:05'),(70,'3:10')):
    rep('last entry '+t+' max4',book(E(l),4,**K),l in(64,66,68));rep('last entry '+t+' max6',book(E(l),6,**K))
rep('only late 2:45-3:00',book(E(68,65),4,**K),1)
rep('only 2:00-2:40',book(E(64,57),4,**K),1)
print('by start candle, alone');
import numpy as np
for a,b in((3,12),(13,24),(25,36),(37,48),(49,56),(57,64),(65,66),(67,68),(69,70)):
    v=[];dy=[]
    for i in LOT:
        G=D[i]['G'];q=E(b,a)(G);z=run(PP[i],G[q],**K)[:,0];d=D[i]['day'][G[q][:,1].astype(int)];ok=np.isfinite(z);v.append(z[ok]);dy.append(d[ok])
    v=np.concatenate(v);dy=np.concatenate(dy);print(a,b,len(v),'win %.0f%% avg %.0f'%(100*(v>0).mean(),v.mean()),{y:round(v[np.char.startswith(dy.astype(str),y)].mean()) for y in('2022','2023','2024','2025','2026')})
