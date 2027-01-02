import warnings;warnings.filterwarnings('ignore')
from port import *
s=open('hunt.py').read().replace("        if q<1:continue","        if q<1:\n            if per*lot+47.2>CAPR:continue\n            q=1").replace("def sim(G","CAPR=5000.\n@nb.njit()\ndef sim(G").replace("@nb.njit()\nCAPR","CAPR")
open('hunt1.py','w').write(s);import hunt1,port
K=dict(ex=0,cut=.75,nf=0,itm=0);E=lambda G:(G[:,J['volx']]>=.84)&((G[:,J['dayp']]>-.08)|(G[:,0]==3))&(G[:,J['strad']]<.75)
for i in LOT:
    G=D[i]['G'];q=E(G);a=run(PP[i],G[q],**K)[:,0];b=hunt1.run(PP[i],G[q],**K)[:,0];n=~np.isfinite(a);m=n&np.isfinite(b);print(i,'pass rules',q.sum(),'no lot in 2000 plan',n.sum(),'of those one lot within 5000:',m.sum(),'win %.0f%% sum %.0f avg %.0f'%(100*(b[m]>0).mean(),b[m].sum(),b[m].mean()))
rep('now (plan 2000)',book(E,4,**K),1)
port.run=hunt1.run
import builtins
port.book.__globals__['run']=hunt1.run
rep('one lot allowed up to 5000 loss, max4',port.book(E,4,**K),1);rep('same, no cap',port.book(E,99,**K),1)
