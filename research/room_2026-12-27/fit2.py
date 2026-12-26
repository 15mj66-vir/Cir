import pickle,sys,numpy as np
sys.path[:0]=['/home/claude/15mj66-vir/cir'];import room
L,N,D=pickle.load(open('sig2.pkl','rb'));K=pickle.load(open('mkt.pkl','rb'));assert K['N']==N
cut=next(i for i,d in enumerate(D) if d>='2023-01-01');DIP=('meanrev','pullback');OFF=DIP+('supertrend','emacross','choch');AG=list(room.AG);c,e20,e50,e200=K['e'];vx=K['vix'];vm=np.array([np.nanmedian(vx[max(0,t-250):t+1]) for t in range(len(vx))])
def st(r):
    if len(r)<8:return f'n{len(r)}'
    return f'n{len(r):5d} win{100*(r>0).mean():3.0f} avg{r.mean():+.3f} pf{r[r>0].sum()/-r[r<0].sum():.2f}'
def mk(j,t):
    B=K['B'];return dict(nf=1 if c[t]>e20[t]>e50[t]>e200[t] or c[t]>e50[t]>e200[t] and e20[t]>e50[t] else -1 if c[t]<e50[t] else 0,br=room.sgn(B[t],.55,.40),bd=room.sgn(B[t]-B[t-10],.05,-.05),hl=room.sgn(K['hi'][t]-K['lo'][t],.01,-.005),vx=room.sgn(-vx[t]/vm[t],-.95,-1.15),se=room.sgn(K['SR'][j,t],.55,.45),rs=room.sgn(np.nan_to_num(K['RS'][j,t],nan=.5),.8,.5))
def prep(f):
    A=list({(x[1],x[2]):x for x in L if f(x[0])}.values());MK=[mk(x[1],x[2]) for x in A];MA=list(MK[0]);return A,MA,np.array([[m[k] for k in MA] for m in MK]),np.array([[room.votes(x[5])[k] for k in AG] for x in A]),np.array([x[4]['trail'][0] for x in A]),np.array([x[2] for x in A]),np.array([x[4]['trail'][1] for x in A])
def fit(V,y,q,a=300.):
    X=np.concatenate([V==1,V==0,V==-1],1).astype(float);m=y[q].mean();W=np.linalg.solve(X[q].T@X[q]+a*np.eye(X.shape[1]),X[q].T@(y[q]-m));return m+X@W,W,m
if __name__=='__main__':
    yr=lambda T:np.array([D[t][:4] for t in T])
    for nm,f in(('MOVE',lambda k:k not in OFF),('DIP',lambda k:k in DIP)):
        A,MA,VM,V,R,T,E=prep(f);tr=T<cut;q=tr&(E<cut);y=np.clip(R,-2,6);print('=====',nm)
        for i,k in enumerate(MA):print('  ',k,' | '.join(f'{w:+d}: {st(R[tr&(VM[:,i]==w)])} / {st(R[~tr&(VM[:,i]==w)])}' for w in(1,0,-1)))
        Pc,_,_=fit(V,y,q);Pm,_,_=fit(VM,y,q);Pa,_,_=fit(np.c_[V,VM],y,q);f_,g_=(V>0).sum(1),(V<0).sum(1);s=VM.sum(1)
        for t,z in(('chart',Pc>0),('market',Pm>0),('chart+market learned',Pa>0),('chart & market',(Pc>0)&(Pm>0)),('chart & count>0',(Pc>0)&(s>0)),('chart & count>=0',(Pc>0)&(s>=0)),('chart & nf>=0',(Pc>0)&(VM[:,0]>=0)),('chart & nf>=0 & br>=0',(Pc>0)&(VM[:,0]>=0)&(VM[:,1]>=0)),('chart & nf>=0 & vx>=0',(Pc>0)&(VM[:,0]>=0)&(VM[:,4]>=0))):
            print(t.ljust(24),'YES',st(R[tr&z]),'|',st(R[~tr&z]),'  NO',st(R[tr&~z]),'|',st(R[~tr&~z]))
        Y=yr(T)
        for u in sorted(set(Y)):print(u,'chart',st(R[(Y==u)&(Pc>0)]),' +count>0',st(R[(Y==u)&(Pc>0)&(s>0)]),' rest',st(R[(Y==u)&(Pc>0)&(s<=0)]))
