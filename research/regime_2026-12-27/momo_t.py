import numpy as np,ctypes as C,glob,pandas as pd,sys,pickle
lib=C.CDLL('./momo.so');dp=np.ctypeslib.ndpointer(float,flags='C');ip=np.ctypeslib.ndpointer(np.int32,flags='C')
lib.run.argtypes=[C.c_int,dp,dp,dp,dp,ip,C.c_int,C.c_double,C.c_int,C.c_int,C.c_double,C.c_void_p,dp,dp,ip,ip,ip]
def run(o,h,l,c,d,k=5,z=2.,day=1,hold=10**6,cost=.0005,f=None):
    a=[np.ascontiguousarray(x,float) for x in(o,h,l,c)];n=len(c);R,P=np.empty(n),np.empty(n);I,S,L=(np.empty(n,np.int32) for _ in range(3));F=None if f is None else np.ascontiguousarray(f,float)
    m=lib.run(n,*a,np.ascontiguousarray(d,np.int32),k,z,day,hold,cost,None if F is None else F.ctypes.data,R,P,I,S,L);return R[:m],P[:m],I[:m],S[:m],L[:m]
def st(r,p):return f'n{len(r):6d} win{100*(r>0).mean():3.0f} avgR{r.mean():+.3f} {100*p.mean():+.3f}% pf{r[r>0].sum()/max(-r[r<0].sum(),1e-9):.2f}' if len(r)>9 else f'n{len(r):6d}'
if __name__=='__main__':
    for nm in ('NIFTY50','BANKNIFTY','NIFTYBANK'):
        X=[pd.read_csv(f) for y in range(2015,2027) for f in glob.glob(f'../mn/1min/{y}/{nm}_1min_{y}.csv')]
        if not X:continue
        X=pd.concat(X);X.columns=[x.lower() for x in X.columns];t=pd.to_datetime(X.timestamp);X=X.assign(t=t).drop_duplicates('t').sort_values('t');X=X[(X.t.dt.hour*60+X.t.dt.minute>=555)&(X.t.dt.hour*60+X.t.dt.minute<930)];print(nm,len(X),X.t.min(),X.t.max())
        day=(X.t.dt.year*10000+X.t.dt.month*100+X.t.dt.day).values;mi=(X.t.dt.hour*60+X.t.dt.minute-555).values
        for m in(1,2,3,5,10,15,20,30,60,120,375):
            g=day.astype(np.int64)*1000+mi//m;b=np.where(np.diff(g,prepend=-1))[0];e=np.r_[b[1:],len(g)]-1;o=X.open.values[b];c=X.close.values[e];h=np.maximum.reduceat(X.high.values,b);l=np.minimum.reduceat(X.low.values,b);d=day[b]
            for ov in ((1,0) if m<375 else (0,)):
                R,P,I,S,L=run(o,h,l,c,d,day=ov);y=d[I]//10000;lt=y<2022
                print(f'{m:4d}min {"day" if ov else "overnight"}'.ljust(18),*[f'{w}: '+st(R[q&lt],P[q&lt])+' | '+st(R[q&~lt],P[q&~lt]) for w,q in(('up',S>0),('down',S<0))],'hold',np.median(L)*m)
