import numpy as np,warnings;warnings.filterwarnings('ignore')
for ix in('NIFTY','SENSEX'):
    z=np.load(ix+'.npz');q={k:z[k] for k in z.files};S=q['S'];C=q['C'];st=float(q['step']);n=len(S);K=q['K0'][:,None]+np.arange(64)[None]*st;m=np.arange(3,375,3);keep=np.ones(n,bool)
    for a in range(n):
        sm=C[a,0][:,m]+C[a,1][:,m];sm=np.where(np.isfinite(sm),sm,1e9);j=sm.argmin(0);x=K[a][j]+C[a,0][j,m]-C[a,1][j,m];e=x/S[a,m]-1;e=e-np.nanmedian(e);keep[a]=(np.abs(e)>.004).sum()<=2
    print(ix,'days dropped',(~keep).sum(),q['day'][~keep][:40])
    for k in('day','S','K0','C','O','V','OI','IV'):q[k]=q[k][keep]
    np.savez(ix+'.npz',**q)
