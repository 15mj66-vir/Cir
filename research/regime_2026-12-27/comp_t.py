import numpy as np,ctypes as C,sys,pickle
from multiprocessing import Pool
sys.path[:0]=['/home/claude/cir'];import quant as Q
lib=C.CDLL('./comp.so');dp=np.ctypeslib.ndpointer(float,flags='C');ip=np.ctypeslib.ndpointer(np.int32,flags='C');dd=C.c_double
lib.run.argtypes=[C.c_int,dp,dp,dp,dp,dp,ip,dd,C.c_int,dd,C.c_int,dd,dd,C.c_int,dp,dp,ip,ip,ip,ip,dp,dp]
def run(o,h,l,c,d,w=3.,nmin=12,q5=1.6,day=1,cost=.0005,cap=3.,ex=0,a=None):
    A=[np.ascontiguousarray(x,float) for x in(o,h,l,c)];a=Q.wilder(Q.true_range(A[1],A[2],A[3]),50 if day else 14) if a is None else a;n=len(c);R,P,V,F=(np.empty(n) for _ in range(4));I,S,L,B=(np.empty(n,np.int32) for _ in range(4));m=lib.run(n,*A,np.ascontiguousarray(a,float),np.ascontiguousarray(d,np.int32),w,nmin,q5,day,cost,cap,ex,R,P,I,S,L,B,V,F);return [x[:m] for x in(R,P,I,S,L,B,V,F)]
def st(r,p):return f'n{len(r):6d} win{100*(r>0).mean():3.0f} avgR{np.clip(r,-3,12).mean():+.3f} {1e4*p.mean():+.1f}bp' if len(r)>9 else f'n{len(r):6d}'
if __name__=='__main__':
    from longr import X,day,mi
    print('NIFTY');
    for m in(1,3,5,15,30,60):
        g=day.astype(np.int64)*1000+mi//m;b=np.where(np.diff(g,prepend=-1))[0];e=np.r_[b[1:],len(g)]-1;o=X.open.values[b];c=X.close.values[e];h=np.maximum.reduceat(X.high.values,b);l=np.minimum.reduceat(X.low.values,b);d=day[b]
        for nm,k in(('time',dict(q5=0)),('time30',dict(q5=0,nmin=30,w=4.)),('size',dict(nmin=0))):
            for ex in(0,1):
                R,P,I,S,L,B,V,F=run(o,h,l,c,d,ex=ex,cost=0,**k);y=d[I]//10000;t=y<2022;print(f'{m}m {nm} ex{ex}'.ljust(16),*[f'{w}: '+st(R[q&t],P[q&t])+' | '+st(R[q&~t],P[q&~t]) for w,q in(('UP',S>0),('DN',S<0))],'(gross)')
