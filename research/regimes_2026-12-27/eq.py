import sys;sys.path.insert(0,'/home/claude/cir')
import numpy as np, trio as TR
z=np.load('pan.npz');A=z['A'].astype(float);I=z['I'];p=np.load('ph.npz');SG,P,U,S=(p[k] for k in('SG','P','U','S'));S=list(S);g=np.random.default_rng(1);n=I[3].copy();T=A.shape[2]
a=SG[S.index('minerv')];Q=np.full_like(P,-1);Q[:,1:]=P[:,:-1];b=SG[S.index('connors')]&(Q==2)
for t in range(1,T):
    if np.isnan(n[t]):n[t]=n[t-1]
C={k:[0,0,0] for k in('DIP','RSI')}
for t in g.choice(np.arange(700,T-1),40,replace=False):
    for i in np.where(U[:,t]|a[:,t]|b[:,t])[0]:
        x=A[:,i,max(0,t-429):t+1];q=~np.isnan(x[3])
        if q.sum()<272:continue
        r=TR.look(*x[:,q])
        k=r['k'] if r else []
        for w,m in(('DIP',a),('RSI',b)):
            C[w][0]+=w in k and m[i,t];C[w][1]+=w in k and not m[i,t];C[w][2]+=w not in k and m[i,t]
print('same, only app, only research',C)
