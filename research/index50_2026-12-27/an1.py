import pickle,numpy as np,bt
from learn import FN
D=pickle.load(open('learn.pkl','rb'))
# every reading alone: result of ATM buying with a 3-ATR trail by quintile of the reading, four samples
good=[i for i,n in enumerate(bt.NAMES) if n not in('sweep','fade2','fade25','choch','last')]
for e in(1,2):
    print('exit',bt.EX[e]);W=[]
    for ix in D:
        day,G,R,T,X,P=D[ix];y=np.clip(R[:,e,0],-2,8);dd=day[G[:,1].astype(int)];ok=np.isfinite(y)&np.isin(G[:,0],good)
        for w in(dd<'2025-01-01',dd>='2025-01-01'):W.append((ix,X[ok&w],y[ok&w]))
    print('all',[round(float(w[2].mean()),3) for w in W],[len(w[2]) for w in W])
    for f,n in enumerate(FN):
        cut=np.unique(np.nanquantile(W[0][1][:,f],[.2,.4,.6,.8])) if n!='exp' else [.5];print('%-6s'%n,' | '.join(' '.join('%+.2f'%w[2][np.digitize(w[1][:,f],cut)==k].mean() if (np.digitize(w[1][:,f],cut)==k).sum()>50 else '  .  ' for k in range(len(cut)+1)) for w in W),np.round(cut,2))
