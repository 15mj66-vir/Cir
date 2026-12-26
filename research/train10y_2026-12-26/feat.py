import numpy as np,numba as nb,sys
W='/home/claude/w/'
z=np.load(W+'pan.npz');A=z['A'];FF=z['F'];IX=z['IX'];S=z['s'];DS=z['d'];N,T=A.shape[1:]
O,H,L,C,V,TO=A[:6]
@nb.njit(parallel=False)
def feats(O,H,L,C,V,TO):
    N,T=C.shape;n=26;X=np.full((n,N,T),np.nan,np.float32);WS=np.array([10,20,40,80,160])
    for i in range(N):
        k=np.where(~np.isnan(C[i]))[0];m=len(k)
        if m<230:continue
        o,h,l,c,v,t=O[i][k],H[i][k],L[i][k],C[i][k],V[i][k],TO[i][k]
        tr=np.empty(m);tr[0]=h[0]-l[0]
        for j in range(1,m):tr[j]=max(h[j],c[j-1])-min(l[j],c[j-1])
        a=np.empty(m);a[0]=tr[0]
        for j in range(1,m):a[j]=a[j-1]+(tr[j]-a[j-1])/14 if j>14 else tr[:j+1].mean()
        def ema(p):
            e=np.empty(m);e[0]=c[0];z=2/(p+1)
            for j in range(1,m):e[j]=e[j-1]+z*(c[j]-e[j-1])
            return e
        e20,e50,e200=ema(20),ema(50),ema(200)
        u=0.;d=0.;u14=0.;d14=0.;r2=np.full(m,50.);r14=np.full(m,50.)
        for j in range(1,m):
            x=c[j]-c[j-1];g=max(x,0);b=max(-x,0);u+=(g-u)/2;d+=(b-d)/2;u14+=(g-u14)/14;d14+=(b-d14)/14
            r2[j]=100*u/(u+d) if u+d>0 else 50;r14[j]=100*u14/(u14+d14) if u14+d14>0 else 50
        for j in range(210,m):
            q=k[j];v50=np.median(v[j-50:j]);hh20,ll20=h[j-20:j].max(),l[j-20:j].min();hh55,ll55=h[j-55:j].max(),l[j-55:j].min();w=min(j,250);hh250,ll250=h[j-w:j].max(),l[j-w:j].min()
            # compression: narrowest box against what a random walk of that length would cover, any length from 10 to 160 days, box ends yesterday
            best=9.;bw=0
            for z in range(5):
                W_=WS[z]
                if j-W_<60:continue
                rg=h[j-W_:j].max()-l[j-W_:j].min();ref=a[j-W_-1]*W_**.5*1.0
                if rg/ref<best:best=rg/ref;bw=W_
            if bw==0:continue
            bh,bl=h[j-bw:j].max(),l[j-bw:j].min()
            er=abs(c[j]-c[j-20])/max(np.abs(np.diff(c[j-20:j+1])).sum(),1e-9)
            nr=1. if h[j-1]-l[j-1]<=(h[j-7:j]-l[j-7:j]).min()+1e-9 else 0.
            X[:,i,q]=np.array([a[j],e20[j],e50[j],e200[j],hh20,ll20,hh55,ll55,hh250,ll250,v[j]/max(v50,1),(c[j]-l[j])/max(h[j]-l[j],1e-9),r2[j],r14[j],best,bw,bh,bl,er,nr,t[j-60:j].mean(),c[j]/c[j-1]-1,c[j]/c[j-20]-1,c[j]/c[j-60]-1,c[j]/c[j-120]-1,o[j]/c[j-1]-1],np.float32)
    return X
if __name__=='__main__':
    X=feats(O,H,L,C,V,TO);np.save(W+'X.npy',X);print(X.shape,float(np.nanpercentile(X[14],5)),float(np.nanpercentile(X[14],20)),float(np.nanpercentile(X[14],50)))
