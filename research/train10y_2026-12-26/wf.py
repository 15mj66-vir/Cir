import numpy as np,sys,warnings,pickle;warnings.filterwarnings('ignore')
W='/home/claude/w/';from sim import *
from sklearn.ensemble import HistGradientBoostingRegressor as HG
Z=np.load(W+'ev.npz');I,J,D,Q,R,XD=[Z[k] for k in('I','J','D','Q','R','XD')];M=np.load(W+'mk.npy');KY=KEYS
def ema(v,p):
    e=np.empty(len(v));e[0]=v[0]
    for t in range(1,len(v)):e[t]=e[t-1]+2/(p+1)*(v[t]-e[t-1])
    return e
n=np.nan_to_num(M[3],nan=8000.);n5,n2,n20=ema(n,50),ema(n,200),ema(n,20);vx=np.nan_to_num(M[4],nan=15.)
with np.errstate(all='ignore'):
    br=np.nanmean(np.where(fno&~np.isnan(X[K['e50']]),C>np.asarray(X[K['e50']]),np.nan),0);nh=np.nansum(ok&(C>np.asarray(X[K['hh250']])),0)-np.nansum(ok&(C<np.asarray(X[K['ll250']])),0)
ret=np.r_[0,np.diff(np.log(n))];rv=np.array([ret[max(0,t-20):t+1].std()*1587 if t>5 else 15 for t in range(T)])
STG=np.where(n>n5,np.where(n5>n2,0,3),np.where(n5>n2,1,2));SN=['Markup','Distribution','Markdown','Accumulation']
yr=np.array([int(d[:4]) for d in DS])
MF=np.stack([n/n20-1,n/n5-1,n/n2-1,n5/n2-1,vx,vx/rv,br,np.nan_to_num(nh),STG,rv]).T
def FE(i,j,d,q):
    f=lambda k:np.asarray(X[K[k]])[i,j];cc=C[i,j];at=f('atr')
    A=[at/cc,cc/f('e20')-1,cc/f('e50')-1,cc/f('e200')-1,(f('hh20')-cc)/at,(f('hh55')-cc)/at,(f('hh250')-cc)/cc,(cc-f('ll250'))/cc,f('vr'),f('pos'),f('r2'),f('r14'),f('comp'),f('cw'),f('er'),np.log(f('to')),f('ret1'),f('ret20'),f('ret60'),f('ret120'),f('gap'),fno[i,j]*1.]
    return np.column_stack(A+[MF[j],q])
if __name__=='__main__':
    g=(D>0)&(Q!=KY.index('RAND'));F=FE(I,J,D,Q)
    # stage table
    E=CB.index((3.,0,0,90));print('long R by stage, exit 3 ATR / 90 days; 2016-26');
    for q,k in enumerate(KY):
        m=(Q==q)&(D>0);print(f'{k:8s}',*[f"{SN[s][:6]} {np.nanmean(R[m&(STG[J]==s),E]):+.2f} ({(m&(STG[J]==s)).sum()})" for s in range(4)])
    P=np.full(len(I),np.nan)
    ev0=np.array([yr[t] for t in range(T)])
    for Y in range(2018,2027):
        t0=np.where(yr==Y)[0][0];tr=g&(XD[:,E]<t0)&(XD[:,E]>=0)&~np.isnan(R[:,E]);te=g&(yr[J]==Y)
        PP=[]
        for s in range(3):
            m=HG(max_iter=150,learning_rate=.04,max_leaf_nodes=16,min_samples_leaf=800,l2_regularization=20,random_state=s,max_features=.4);m.fit(F[tr],np.clip(R[tr,E],-1.3,6));PP.append(m.predict(F[te]))
        P[te]=np.mean(PP,0);p=P[te];r=R[te,E];v=~np.isnan(r);q=np.quantile(p,[.5,.8,.95,.99]);print(Y,'train',tr.sum(),'test',te.sum(),'mean',round(np.nanmean(r),3),'top20/5/1%',*[round(float(np.nanmean(r[p>z])),3) for z in q[1:]],flush=True)
    np.save(W+'P.npy',P)
