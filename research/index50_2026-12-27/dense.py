import pickle,numpy as np,datetime as dt
W=375;N=64;R=pickle.load(open('opt.pkl','rb'))
def carry(X):
    i=np.where(np.isfinite(X),np.arange(X.shape[-1]),0);np.maximum.accumulate(i,-1,out=i);return np.take_along_axis(X,i,-1)
for ix,step in (('NIFTY',50),('SENSEX',100)):
    D=R[ix];k=[d for d in sorted(D) if np.isfinite(D[d]['S']).sum()>=350 and len(D[d]['C'])>=20];n=len(k)
    S=np.zeros((n,W));K0=np.zeros(n);C=np.full((n,2,N,W),np.nan,np.float32);O=C.copy();V=np.zeros((n,W));OI=np.zeros((n,2,W));IV=np.zeros((n,W))
    for a,d in enumerate(k):
        x=D[d];s=carry(x['S'][None])[0];g=np.where(np.isfinite(s))[0];s[:g[0]]=s[g[0]];S[a]=s;ks=[q[0] for q in x['C']];mid=round(np.median(ks)/step)*step;K0[a]=mid-step*(N//2);o=np.zeros((2,N,W))
        for (K,cp),c in x['C'].items():
            j=int(round((K-K0[a])/step))
            if 0<=j<N and abs(K0[a]+j*step-K)<1: O[a,cp,j]=c[0];C[a,cp,j]=c[3];V[a]+=np.nan_to_num(c[4]);o[cp,j]=np.nan_to_num(c[5])
        # open interest change over 30 minutes on strikes seen at both ends
        for cp in (0,1):
            z=o[cp];d30=np.where((z[:,30:]>0)&(z[:,:-30]>0),z[:,30:]-z[:,:-30],0).sum(0);t=np.where((z[:,30:]>0)&(z[:,:-30]>0),z[:,30:],0).sum(0);OI[a,cp,30:]=d30/np.maximum(t,1)
        IV[a]=np.nan_to_num(carry(np.nanmean(x['iv'],0)[None])[0]) if np.isfinite(x['iv']).any() else 0
    day=np.array([(dt.date(1970,1,1)+dt.timedelta(d)).isoformat() for d in k]);np.savez(f'{ix}.npz',day=day,S=S,K0=K0,C=C,O=O,V=V,OI=OI,IV=IV,step=step)
    # parity check and expiry day
    j=np.round((S-K0[:,None])/step).astype(int).clip(0,N-1);aa=np.arange(n)[:,None];m=np.arange(W)[None];ce=C[aa,0,j,m];pe=C[aa,1,j,m];e=(ce-pe)-(S-(K0[:,None]+j*step))
    print(ix,n,'parity error median',np.nanmedian(np.abs(e)),'90%',np.nanquantile(np.abs(e),.9),'missing ATM',np.isnan(ce).mean().round(4)); st=(ce+pe)[:,365]/S[:,365]*100
    ex=np.array([dt.date.fromisoformat(x).weekday() for x in day]);print('expiry-like days',(st<.2).sum(),np.bincount(ex[st<.2],minlength=7),'IV med',np.median(IV[:,100]))
