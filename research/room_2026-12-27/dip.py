import pickle,sys,numpy as np
sys.path[:0]=['/home/claude/15mj66-vir/cir'];import room
from fit import L,D,cut,AG,st
A=list({(x[1],x[2]):x for x in L if x[0] in('meanrev','pullback')}.values());B=list({(x[1],x[2]):x for x in L if x[0] not in('meanrev','pullback','supertrend','emacross','choch')}.values())
for nm,A in(('DIP',A),('MOVE',B)):
    V=np.array([[room.votes(x[5])[k] for k in AG] for x in A]);R=np.array([x[4]['trail'][0] for x in A]);T=np.array([x[2] for x in A]);E=np.array([x[4]['trail'][1] for x in A]);tr=T<cut;q=tr&(E<cut);X=np.concatenate([(V==1),(V==0),(V==-1)],1).astype(float);y=np.clip(R,-2,6);m=y[q].mean();W=np.linalg.solve(X[q].T@X[q]+300*np.eye(30),X[q].T@(y[q]-m));P=m+X@W
    print(nm);[print(' th',th,'YES',st(R[tr&(P>th)]),'|',st(R[~tr&(P>th)]),' NO',st(R[tr&(P<=th)]),'|',st(R[~tr&(P<=th)])) for th in(-.05,0,.05,.1)]
    for i,k in enumerate(AG):print('  ',k,' | '.join(f'{w:+d}: {st(R[tr&(V[:,i]==w)])} / {st(R[~tr&(V[:,i]==w)])}' for w in(1,0,-1)))
