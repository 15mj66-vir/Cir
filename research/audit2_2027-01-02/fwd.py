"""The index that the options themselves price (strike + CALL - PUT at the money, minute by minute). An option cannot be worth less than its distance to this, but it can be worth less than its distance to the cash index: the older studies took the cash index as floor and so sold PUTs too dear."""
import numpy as np
def forward(z):
    S,C,K0,st=z['S'],z['C'],z['K0'],float(z['step']);n,W=S.shape;F=np.full((n,W),np.nan)
    K=K0[:,None]+np.arange(64)[None]*st
    for d in range(n):
        s=C[d,0].astype(float)+C[d,1];j=np.where(np.isfinite(s),np.abs(K[d][:,None]-S[d][None]),1e9);g=np.sort(j,0);o=np.argsort(j,0)[:3];m=np.arange(W);v=np.stack([K[d][o[k]]+C[d,0][o[k],m]-C[d,1][o[k],m] for k in range(3)]);v=np.where(g[:3]<1e8,v,np.nan)
        with np.errstate(all='ignore'):
            import warnings;warnings.simplefilter('ignore');gap=np.nanmedian(v,0)-S[d]
        # smooth the gap over nine minutes, carry when missing
        q=np.array([np.nanmedian(gap[max(0,i-8):i+1]) for i in m]);i=np.where(np.isfinite(q),m,0);np.maximum.accumulate(i,out=i);q=q[i];q=np.where(np.isfinite(q),q,0);F[d]=S[d]+q
    return F
if __name__=='__main__':
    for ix in('NIFTY','SENSEX'):
        z=np.load(ix+'.npz');F=forward(z);np.save('F_'+ix+'.npy',F);g=F-z['S'];print(ix,'gap to the cash index: median %.1f, 5%% %.1f, 95%% %.1f'%(np.median(g),*np.quantile(g,[.05,.95])))
