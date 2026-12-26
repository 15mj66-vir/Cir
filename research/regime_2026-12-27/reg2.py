import numpy as np,json
from an import *
rng=np.random.default_rng(1)
def V7(x,kind):
    d=x['st'];t=x['ts']>=75;return dict(ts=d if t else 0,db=1 if x['db']>.4 else -1 if x['db']<-.1 else 0,rv=-1 if x['pc']>.85 else 0,ax=(1 if x['dip']>x['dim'] else -1) if x['adx']>=35 else 0,tn=d if (x['age'] or 99)>3 else 0,mp=1 if x['fw'] is not None and x['fw']>2.5 and x['fu']>=55 else -1 if x['fw'] is not None and x['fw']<-2.5 and x['fu']<=45 else 0)
for nm,f in(('MOVE',lambda k:k not in fit2.OFF),('DIP',lambda k:k in fit2.DIP)):
    A,MA,VM,V,R,T,E=fit2.prep(f);tr=T<cut;X=[O[x[1],x[2]] for x in A];yes=base(A,VM,V) if nm=='MOVE' else V[:,fit2.AG.index('wk')]>0;W=[V7(x,nm) for x in X];s=np.array([sum(w.values()) for w in W]);stt=np.array([x['st'] for x in X]);ts=np.array([x['ts'] for x in X]);pc=np.array([x['pc'] for x in X]);age=np.array([x['age'] or 99 for x in X]);Y=np.array([D[t][:4] for t in T])
    print('=====',nm)
    for t,z in(('now',yes),('+ share not down',yes&(stt>=0)),('+ share up',yes&(stt>0)),('+ sum>0',yes&(s>0)),('+ sum>=2',yes&(s>=2)),('+ sum>=3',yes&(s>=3)),('+ pc<=.85',yes&(pc<=.85)),('+ts>=75',yes&(ts>=75)),('+up,pc<=.85',yes&(stt>0)&(pc<=.85)),('+up,pc<=.85,age>3',yes&(stt>0)&(pc<=.85)&(age>3)),('+ts75,pc<=.85',yes&(ts>=75)&(pc<=.85))):
        by=[R[(Y==y)&z].mean() for y in sorted(set(Y))];print(t.ljust(20),st(R[tr&z]),'|',st(R[~tr&z]),' left out',st(R[tr&yes&~z]),'|',st(R[~tr&yes&~z]),' yrs>0',sum(b>0 for b in by),np.round(by,2))
