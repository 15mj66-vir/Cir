"""His question, 16:28: can a false breakout be seen beforehand (volume, open interest, premium), and if not, can the trade be let go on the very next candle; and can the trap be traded the other way?"""
import warnings;warnings.filterwarnings('ignore')
import hunte
from good_rule import *
LV={};AUX={}
for i,ix in enumerate(LOT):
    G,_=hunte.signals(PP[ix],D[ix]['TH']);assert np.allclose(np.nan_to_num(G[:,:20]),np.nan_to_num(D[ix]['G'][:,:20]));LV[ix]=G[:,20]
    z=np.load(ix+'.npz');V=z['V'].reshape(len(z['S']),75,5).sum(2);OI=z['OI'];IV=z['IV'];C5=PP[ix]['C'];d=G[:,1].astype(int);b=G[:,2].astype(int);s=G[:,3];m=b*5+4
    av=np.array([V[a,max(c-12,0):c].mean() if c else np.nan for a,c in zip(d,b)]);ty=np.array([V[max(a-10,0):a,c].mean() if a>3 else np.nan for a,c in zip(d,b)])
    oc,op=OI[d,0,m],OI[d,1,m];AUX[ix]=dict(vol_hour=V[d,b]/np.maximum(av,1),vol_usual=V[d,b]/np.maximum(ty,1),oi_same=np.where(s>0,oc,op),oi_other=np.where(s>0,op,oc),oi_push=(op-oc)*s,iv_15=IV[d,m]/np.maximum(IV[d,np.maximum(m-15,0)],1e-9)-1,body=G[:,J['body']],stretch=G[:,J['mom6']],strong=G[:,J['volx']],twin=np.full(len(G),np.nan))
# the other index breaking too: its last half hour on the same side
for ix,o in(('NIFTY','SENSEX'),('SENSEX','NIFTY')):
    dd={str(x):k for k,x in enumerate(D[o]['day'])};G=D[ix]['G'];So=PP[o]['S'];k=np.array([dd.get(str(x),-1) for x in D[ix]['day']])[G[:,1].astype(int)];m=(G[:,2]*5+4).astype(int);AUX[ix]['twin']=np.where(k>=0,(So[k,m]/So[k,np.maximum(m-30,0)]-1)*G[:,3]*1e4,np.nan)
if __name__=='__main__':
    R=[];A_={k:[] for k in AUX['NIFTY']};DY=[]
    for i,ix in enumerate(LOT):
        G=D[ix]['G'];Z=run2(PP[ix],G,be=4.);q=RULE(G)&np.isfinite(Z[:,0])&(G[:,0]<=1);R.append(Z[q]);DY.append(D[ix]['day'][G[q][:,1].astype(int)]);[A_[k].append(AUX[ix][k][q]) for k in A_]
    Z=np.concatenate(R);DY=np.concatenate(DY).astype(str);y=Z[:,1];a_=DY<'2025'
    print('breakouts and springs inside the rule:',len(y));print('fifths of each reading (lowest to highest): average result in planned losses, before 2025 | 2025-26')
    for k,v in A_.items():
        x=np.concatenate(v);ok=np.isfinite(x);e=np.nanquantile(x[a_&ok],[.2,.4,.6,.8]);b=np.digitize(x,e);print('%-10s'%k,' '.join('%+.2f'%y[a_&ok&(b==j)].mean() for j in range(5)),'|',' '.join('%+.2f'%y[~a_&ok&(b==j)].mean() for j in range(5)))
