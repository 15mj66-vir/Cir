"""Six engines of the micro lab that can be tested on daily NSE data, each as a complete buying rule. Written down before the test was run; none was changed afterwards."""
import numpy as np, quant as Q, micromath as X, methods as G
def mats(C):
    r=np.nan_to_num(C[:,1:]/C[:,:-1]-1,nan=0.,posinf=0.,neginf=0.);r=np.c_[np.zeros(len(C)),np.clip(r,-.25,.25)];return r
def residual(r,U,n=252,skip=21):
    """Own strength after the market's part is taken out: sum of residuals over the year without the last month, over their spread."""
    m=np.array([r[U[:,t],t].mean() if U[:,t].any() else 0 for t in range(r.shape[1])]);s=lambda x:G.msum(x,n);M=np.broadcast_to(m,r.shape)
    sx,sy,sxx,sxy,syy=s(M),s(r),s(M*M),s(M*r),s(r*r);b=(sxy-sx*sy/n)/(sxx-sx*sx/n);k=n-skip;lag=lambda x:G.mlag(G.msum(x,k),skip);e=lag(r)-b*lag(M)-(sy-b*sx)/n*0
    v=np.sqrt(np.maximum((syy-sy*sy/n-b*(sxy-sx*sy/n))/n,1e-12));return e/v/np.sqrt(k),m
def signals(f,rr):
    o,h,l,c,v=(f[k] for k in 'ohlcv');new=(c>f['hh20'])&(Q.shift(c)<=Q.shift(f['hh20']));up=c>f['e200'];ret=np.diff(c,prepend=c[0])/np.r_[c[0],c[:-1]]
    il=np.abs(ret)/np.maximum(c*v,1)*1e9;a=Q.sma(il,20)/np.maximum(Q.sma(il,250),1e-12);ab=np.abs(ret);sg=np.sqrt(np.pi/2*np.maximum(Q.sma(ab*np.r_[ab[:1],ab[:-1]],60),1e-10));S={}
    with np.errstate(invalid='ignore'):
        S['resmom']=G.fresh(new&up&(rr>=.95))
        S['impact']=G.fresh(new&up&(a<.6)&(f['cpos']>.6))
        S['jump']=G.fresh((ret>4*Q.shift(sg))&(f['cpos']>.7)&(f['vr']>2.5)&up)
        t=np.full(len(c),np.nan);z=-ret
        if len(c)>=250: w=np.lib.stride_tricks.sliding_window_view(z,250);t[249:]=np.partition(w,-4,axis=1)[:,-4]
        S['tail']=G.fresh(new&up&(f['mom']>.3)&(t<2.2*Q.roll_std(ret,120)))
    y=np.log(c);x0,x1=y[0],0.;k1=np.empty(len(y));k2=np.empty(len(y));P=np.eye(2)*1e-3;R=4e-4;W=np.diag([.02*R,.02*R/50]);F=np.array([[1.,1.],[0.,1.]])
    K=None
    for i in range(300):
        P=F@P@F.T+W;s=P[0,0]+R;K=P[:,0]/s;P=P-np.outer(K,P[0])
    for i in range(len(y)): p=x0+x1;e=y[i]-p;x0=p+K[0]*e;x1+=K[1]*e;k1[i]=x0;k2[i]=x1
    with np.errstate(invalid='ignore'):S['kalman']=G.fresh((k2>0)&(Q.shift(k2)<=0)&(c>f['e200'])&(rr>=.5))
    return S
