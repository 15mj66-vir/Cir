"""Can a learner, taught only on the past, tell the good setups from the bad ones? Walk forward by half-years."""
import warnings;warnings.filterwarnings('ignore')
from s2 import *
from sklearn.ensemble import HistGradientBoostingRegressor as HG, HistGradientBoostingClassifier as HC
from sklearn.linear_model import Ridge
Z={ix:run2(PP[ix],D[ix]['G']) for ix in LOT}
X_=[];Y=[];DY=[];IX=[];GI=[]
for i,ix in enumerate(LOT):
    G=D[ix]['G'];wd=np.array([np.datetime64(d).astype('datetime64[D]').astype(int)%7 for d in D[ix]['day']])[G[:,1].astype(int)]
    X_.append(np.c_[G[:,0],G[:,3],G[:,6:],G[:,4]/G[:,5],G[:,5]/PP[ix]['S'][G[:,1].astype(int),0]*1e4,wd,np.full(len(G),i)]);Y.append(Z[ix][:,1]);DY.append(D[ix]['day'][G[:,1].astype(int)]);IX.append(np.full(len(G),i));GI.append(np.arange(len(G)))
X_=np.concatenate(X_);Y=np.concatenate(Y);DY=np.concatenate(DY).astype(str);IX=np.concatenate(IX);ok=np.isfinite(Y);X_=np.where(np.isfinite(X_),X_,-9)
cuts=['2024-01','2024-07','2025-01','2025-07','2026-01','2026-07','2099'];P_={n:np.full(len(Y),np.nan) for n in('tree','ridge','win')};TQ={n:np.full(len(Y),np.nan) for n in P_}
for a,b in zip(cuts,cuts[1:]):
    tr=ok&(DY<a);te=(DY>=a)&(DY<b);y=np.clip(Y[tr],-2,6)
    M={'tree':HG(max_depth=4,max_iter=150,learning_rate=.03,min_samples_leaf=400,l2_regularization=50,random_state=0),'win':HC(max_depth=4,max_iter=150,learning_rate=.03,min_samples_leaf=400,l2_regularization=50,random_state=0)}
    M['tree'].fit(X_[tr],y);M['win'].fit(X_[tr],Y[tr]>1);mu,sd=X_[tr].mean(0),X_[tr].std(0)+1e-9;r=Ridge(1000).fit(np.clip((X_[tr]-mu)/sd,-4,4),y)
    for n,f in(('tree',lambda q:M['tree'].predict(q)),('win',lambda q:M['win'].predict_proba(q)[:,1]),('ridge',lambda q:r.predict(np.clip((q-mu)/sd,-4,4)))):
        p0=f(X_[tr]);P_[n][te]=(np.searchsorted(np.sort(p0),f(X_[te]))/len(p0))
T0=[t for t in book2(CH) if t[0]>='2024'];
def rr(t,T):
    dy=np.array([x[0] for x in T]).astype(str);y=np.array([x[4] for x in T]);u,v=np.unique(dy,return_inverse=True);s=np.bincount(v,y);e=np.cumsum(s);print('%-40s n%5d win%3.0f tot%8.0f fall%7.0f t%+.1f'%(t,len(y),100*(y>0).mean(),y.sum(),(np.maximum.accumulate(np.r_[0,e])[1:]-e).max(),s.mean()/s.std()*len(s)**.5),{k:int(y[np.char.startswith(dy,k)].sum()) for k in('2024','2025','2026')},flush=True)
rr('rule now, 2024-26',T0)
off={0:0,1:len(D['NIFTY']['G'])}
for n in P_:
    for q in(.7,.8,.9,.95):
        def mk(G,_s=[0]):
            i=0 if len(G)==len(D['NIFTY']['G']) else 1;p=P_[n][off[i]:off[i]+len(G)];return p>=q
        rr(f'learner {n}, top {100*(1-q):.0f}%',book2(mk))
        def mk2(G):return mk(G)&CH(G)
        if q<.9:rr(f'   and the rule',book2(mk2))
