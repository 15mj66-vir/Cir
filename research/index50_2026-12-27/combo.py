import pickle,numpy as np,bt
from learn import FN
D=pickle.load(open('learn.pkl','rb'));I={n:i for i,n in enumerate(FN)};good=[i for i,n in enumerate(bt.NAMES) if n not in('sweep','fade2','fade25','choch','last')]
def team(m,e,f,mx=2,setups=good):
    o=[]
    for ix in D:
        day,G,R,T,X,P=D[ix];k=np.where(m(X)&np.isin(G[:,0],setups)&np.isfinite(R[:,e,f]))[0];k=k[np.lexsort((G[k,2],G[k,1]))];r=[];ld=-1
        for a in k:
            d=G[a,1]
            if d!=ld:ld=d;free=0;n=0
            if (G[a,2]+1)*5>=free and n<mx:r.append((day[int(d)],R[a,e,f]));free=T[a,e];n+=1
        dd=np.array([x[0] for x in r]);y=np.array([x[1] for x in r])
        for w in(dd<'2025-01-01',dd>='2025-01-01'):
            z=y[w];o.append('n%4d %+.3f w%.2f t%5.2f'%(len(z),z.mean(),(z>0).mean(),z.mean()/z.std()*len(z)**.5) if len(z)>5 else 'few')
    return ' | '.join(o)
M={'all':lambda X:X[:,0]>-99,'inPD>1':lambda X:X[:,I['inPD']]>1,'ivrv>1.47':lambda X:X[:,I['iv_rv']]>1.47,'dist>2.5':lambda X:X[:,I['dist']]>2.5,'inPD&dist':lambda X:(X[:,I['inPD']]>1)&(X[:,I['dist']]>2.5),'inPD&ivrv1.2':lambda X:(X[:,I['inPD']]>1)&(X[:,I['iv_rv']]>1.2),'inPD&ivrv&dist':lambda X:(X[:,I['inPD']]>1)&(X[:,I['iv_rv']]>1.2)&(X[:,I['dist']]>2.5),'inPD&strad<1':lambda X:(X[:,I['inPD']]>1)&(X[:,I['strad']]<1),'inPD&strad<1&dist':lambda X:(X[:,I['inPD']]>1)&(X[:,I['strad']]<1)&(X[:,I['dist']]>2),'inPD&day>.3':lambda X:(X[:,I['inPD']]>1)&(X[:,I['day']]>.3)}
for e in(1,2,4,6):
    for f in(0,1,3):
        print(bt.EX[e],bt.FO[f]);[print('  %-18s'%k,team(m,e,f)) for k,m in M.items()]
